"""Проверка и загрузка обновления в отдельном потоке, чтобы лисёнок не замирал."""

import threading
from enum import Enum

from PySide6.QtCore import QObject, QTimer, Signal

from fox import updater
from fox.core.i18n import tr
from fox.core.update import UpdateError, is_newer, parse_release
from fox.paths import FROZEN, ROOT
from fox.version import VERSION

CLEAN_MS = 5000


class UpdateState(Enum):
    IDLE = "idle"
    CHECKING = "checking"
    LATEST = "latest"
    FOUND = "found"
    DOWNLOADING = "downloading"
    READY = "ready"  # скачано и проверено, можно перезапускаться
    INSTALLING = "installing"


BUSY = (UpdateState.CHECKING, UpdateState.DOWNLOADING, UpdateState.INSTALLING)


class UpdateService(QObject):
    changed = Signal()
    ready = Signal()
    restart_requested = Signal()
    _finished = Signal(object, object, object)
    _progressed = Signal(int)

    def __init__(self, source, arguments=(), root=ROOT, can_install=FROZEN, version=VERSION,
                 parent=None):
        """arguments — ключи, с которыми программа запустится после обновления."""
        super().__init__(parent)
        self._source = source
        self._arguments = arguments
        self._root = root
        self._cancel = threading.Event()
        self.can_install = can_install
        self.version = version
        self.state = UpdateState.IDLE
        self.release = None
        self.error = ""
        self.percent = 0
        self.changed_files = []  # их пользователь менял сам
        self.result = updater.read_result(root) if can_install else None
        if can_install:
            QTimer.singleShot(0, lambda: updater.confirm_start(root))
            # Установщик ещё закрывается, поэтому его файлы убираем чуть позже.
            QTimer.singleShot(CLEAN_MS, self._clean)
        self._finished.connect(self._finish)
        self._progressed.connect(self._show_progress)

    @property
    def busy(self):
        return self.state in BUSY

    def check(self):
        if not self.busy:
            self._run(UpdateState.CHECKING, lambda: parse_release(self._source.latest()),
                      self._checked, UpdateState.IDLE)

    def download(self):
        if self.state is not UpdateState.FOUND or not self.can_install:
            return
        self._cancel.clear()
        self.percent = 0
        self._run(
            UpdateState.DOWNLOADING,
            lambda: updater.prepare(self._source, self.release, self._root,
                                    self._progressed.emit, self._cancel.is_set),
            self._downloaded, UpdateState.FOUND,
        )

    def install(self):
        if self.state is UpdateState.READY:
            self._run(UpdateState.INSTALLING, lambda: updater.launch(self._root, self._arguments),
                      self._launched, UpdateState.FOUND)

    def cancel(self):
        self._cancel.set()

    def _run(self, state, work, done, failed):
        """Выполняет work в потоке, затем done(результат) или возврат в состояние failed."""
        self.error = ""
        self.result = None
        self._set(state)

        def job():
            try:
                self._finished.emit(done, work(), None)
            except UpdateError as error:
                self._finished.emit(None, failed, str(error))
            except Exception:
                self._finished.emit(None, failed, tr("update.unknown"))

        threading.Thread(target=job, daemon=True).start()

    def _finish(self, done, value, error):
        if done:
            done(value)
        else:
            self.error = error
            self._set(value)

    def _show_progress(self, percent):
        if percent != self.percent:
            self.percent = percent
            self.changed.emit()

    def _checked(self, release):
        self.release = release
        self._set(UpdateState.FOUND if is_newer(release.version, self.version)
                  else UpdateState.LATEST)

    def _downloaded(self, changed_files):
        self.changed_files = changed_files
        self._set(UpdateState.READY)
        self.ready.emit()

    def _launched(self, _):
        self.restart_requested.emit()

    def _set(self, state):
        self.state = state
        self.changed.emit()

    def _clean(self):
        if self.state not in (UpdateState.DOWNLOADING, UpdateState.READY, UpdateState.INSTALLING):
            updater.clean(self._root)

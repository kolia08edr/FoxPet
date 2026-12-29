"""Запускает фокус-сессию, следит за таймером и выдаёт бонус."""

from datetime import datetime

from PySide6.QtCore import QObject, QTimer, Signal

from fox.core.categories import Category
from fox.core.focus import FocusSession, FocusStatus
from fox.core.tracker import Status

TICK_MS = 1000


class FocusService(QObject):
    changed = Signal()  # осталось меньше времени или сменилось состояние
    active_changed = Signal(bool)
    completed = Signal(float)  # сколько монет получено

    def __init__(self, activity, game, rule, now=datetime.now, parent=None):
        super().__init__(parent)
        self._activity = activity
        self._game = game
        self._now = now
        self._session = None
        self.rule = rule
        self.last_status = None  # чем закончилась прошлая сессия: DONE, LOST или None
        self._timer = QTimer(self, interval=TICK_MS)
        self._timer.timeout.connect(self.tick)
        activity.paused_changed.connect(lambda _: self.changed.emit())

    @property
    def active(self):
        return self._session is not None

    @property
    def waiting(self):
        return self.active and self._session.status is FocusStatus.WAITING

    @property
    def can_start(self):
        return not self.active and not self._activity.paused

    @property
    def seconds_left(self):
        return self._session.seconds_left if self.active else self.rule.minutes * 60

    @property
    def coins(self):
        """Сколько монет даст полная сессия."""
        return self._game.focus_coins(self.rule)

    def start(self):
        if not self.can_start:
            return
        now = self._now()
        self._activity.mark_present(now)
        self._session = FocusSession(self.rule, now)
        self.last_status = None
        self._timer.start()
        self.active_changed.emit(True)
        self.changed.emit()

    def stop(self):
        """Досрочная остановка: без бонуса."""
        if self.active:
            self._finish(None)

    def toggle(self):
        self.stop() if self.active else self.start()

    def tick(self):
        if not self.active:
            return
        now = self._now()
        status = self._session.update(now, self._present())
        if status is FocusStatus.DONE:
            # Иначе перерыву после сессии могло бы не хватить пары секунд работы.
            self._activity.mark_present(now)
            self._finish(status)
            self.completed.emit(self._game.complete_focus(self.rule))
        elif status is FocusStatus.LOST:
            self._finish(status)
        else:
            self.changed.emit()

    def _finish(self, status):
        self._timer.stop()
        self._session = None
        self.last_status = status
        self.active_changed.emit(False)
        self.changed.emit()

    def _present(self):
        last = self._activity.last
        if last.status is Status.COUNTING:
            return last.category not in (Category.GAMES, Category.REST)
        # Исключённая программа или окно самого лисёнка: видно только, есть ли ввод.
        return (
            last.status is Status.SKIPPED
            and self._activity.idle <= self._activity.limits.normal * 60
        )

"""Окно «Обновление». В интернет программа выходит только по кнопкам из него."""

from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget,
)

from fox.core.i18n import tr
from fox.ui.blocks import MARGIN, Bar, Card, give_role
from fox.update_service import UpdateState


def status_text(updates):
    state, release = updates.state, updates.release
    if updates.error:
        return updates.error
    if state is UpdateState.CHECKING:
        return tr("update.checking")
    if state is UpdateState.LATEST:
        return tr("update.latest")
    if state is UpdateState.FOUND:
        return tr("update.found", version=release.version, size=f"{release.size / 2**20:.0f}")
    if state is UpdateState.DOWNLOADING:
        return tr("update.downloading", version=release.version)
    if state is UpdateState.READY:
        return tr("update.ready", version=release.version)
    if state is UpdateState.INSTALLING:
        return tr("update.installing")
    if updates.result:
        return result_text(updates.result)
    return tr("update.start")


def result_text(result):
    if not result.get("ok"):
        return tr("update.failed", reason=result.get("reason", "")).strip()
    text = tr("update.done", version=result.get("to"))
    if result.get("saved"):
        text += "\n" + tr("update.saved", folder=result["saved"])
    return text


def note_text(updates, focus):
    lines = []
    if not updates.can_install:
        lines.append(tr("update.sources"))
    elif updates.state in (UpdateState.FOUND, UpdateState.DOWNLOADING, UpdateState.READY):
        lines.append(tr("update.keeps"))
        if focus.active:
            lines.append(tr("update.focus"))
    if updates.state is UpdateState.READY and updates.changed_files:
        names = ", ".join(updates.changed_files[:5])
        more = len(updates.changed_files) - 5
        if more > 0:
            names = tr("update.more", names=names, n=more)
        lines.append(tr("update.changed", names=names))
    return "\n".join(lines)


class UpdateWindow(QWidget):
    def __init__(self, updates, focus, icon):
        super().__init__()
        self._updates = updates
        self._focus = focus
        self._agreed = False  # согласие прервать фокус-сессию
        self.setWindowTitle(tr("update.title"))
        self.setWindowIcon(icon)
        self.resize(520, 380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(16)
        block = Card()
        self.version_label = QLabel(tr("settings.version", version=updates.version))
        give_role(self.version_label, "title")
        self.status_label, self.note_label = QLabel(), QLabel()
        for label in (self.status_label, self.note_label):
            label.setWordWrap(True)
        self.notes = QPlainTextEdit(readOnly=True)
        self.bar = Bar()
        self.bar.setRange(0, 100)
        self.bar.setFormat("%p%")
        row = QHBoxLayout()
        self.check_button = QPushButton(tr("update.check"))
        self.check_button.clicked.connect(lambda: updates.check())
        self.update_button = QPushButton(tr("button.update"))
        self.update_button.clicked.connect(self._update)
        self.cancel_button = QPushButton(tr("update.cancel"))
        self.cancel_button.clicked.connect(lambda: updates.cancel())
        row.addWidget(self.check_button)
        row.addStretch()
        row.addWidget(self.cancel_button)
        row.addWidget(self.update_button)
        for widget in (self.version_label, self.status_label, self.bar, self.notes, self.note_label):
            # Описание занимает всё место.
            block.body.addWidget(widget, 1 if widget is self.notes else 0)
        block.body.addStretch()
        layout.addWidget(block, stretch=1)
        layout.addLayout(row)
        updates.changed.connect(self.refresh)
        updates.ready.connect(self._install)
        focus.active_changed.connect(self.refresh)
        self.refresh()

    def open(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh(self, *_):
        updates, state = self._updates, self._updates.state
        offered = state in (UpdateState.FOUND, UpdateState.DOWNLOADING, UpdateState.READY)
        self.status_label.setText(status_text(updates))
        note = note_text(updates, self._focus)
        self.note_label.setText(note)
        self.note_label.setVisible(bool(note))
        notes = updates.release.notes if offered else ""
        if notes != self.notes.toPlainText():
            self.notes.setPlainText(notes)
        self.notes.setVisible(bool(notes))
        self.bar.setVisible(state is UpdateState.DOWNLOADING)
        self.bar.setValue(updates.percent)
        self.check_button.setEnabled(not updates.busy)
        self.cancel_button.setVisible(state is UpdateState.DOWNLOADING)
        self.update_button.setVisible(offered)
        self.update_button.setEnabled(updates.can_install and not updates.busy)

    def _update(self):
        self._agreed = False
        if not self._may_interrupt():
            return
        if self._updates.state is UpdateState.READY:
            self._updates.install()
        else:
            self._updates.download()

    def _install(self):
        """Скачано. Сессию могли начать и во время загрузки, поэтому спрашиваем ещё раз."""
        if self._may_interrupt():
            self._updates.install()

    def _may_interrupt(self):
        if not self._focus.active or self._agreed:
            return True
        self._agreed = self._confirm()
        return self._agreed

    def _confirm(self):
        dialog = QMessageBox(self)
        dialog.setWindowTitle(tr("update.focus_title"))
        dialog.setText(tr("update.focus_ask"))
        update = dialog.addButton(tr("button.update"), QMessageBox.ButtonRole.AcceptRole)
        later = dialog.addButton(tr("button.later"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(later)
        dialog.setEscapeButton(later)
        dialog.exec()
        return dialog.clickedButton() is update

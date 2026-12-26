"""Окно «Обновление». В интернет программа выходит только по кнопкам из него."""

from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QVBoxLayout,
    QWidget,
)

from fox.update_service import UpdateState


def status_text(updates):
    state, release = updates.state, updates.release
    if updates.error:
        return updates.error
    if state is UpdateState.CHECKING:
        return "Проверяю…"
    if state is UpdateState.LATEST:
        return "У вас последняя версия."
    if state is UpdateState.FOUND:
        return f"Есть новая версия {release.version} ({release.size / 2**20:.0f} МБ)."
    if state is UpdateState.DOWNLOADING:
        return f"Скачиваю версию {release.version}…"
    if state is UpdateState.READY:
        return f"Версия {release.version} скачана и проверена."
    if state is UpdateState.INSTALLING:
        return "Программа сейчас перезапустится…"
    if updates.result:
        return result_text(updates.result)
    return "Нажмите кнопку, чтобы узнать, есть ли новая версия."


def result_text(result):
    if not result.get("ok"):
        return f"Обновиться не получилось, работает прежняя версия. {result.get('reason', '')}".strip()
    text = f"Готово, программа обновлена до версии {result.get('to')}."
    if result.get("saved"):
        text += (
            f"\nФайлы, которые вы меняли, сохранены в папке программы: «{result['saved']}». "
            "Сейчас работают новые."
        )
    return text


def note_text(updates, focus):
    lines = []
    if not updates.can_install:
        lines.append(
            "Программа запущена из исходников, поэтому установить обновление отсюда нельзя."
        )
    elif updates.state in (UpdateState.FOUND, UpdateState.DOWNLOADING, UpdateState.READY):
        lines.append("Прогресс и настройки сохранятся. Программа закроется и запустится снова.")
        if focus.active:
            lines.append("Сейчас идёт фокус-сессия: обновление прервёт её без бонуса.")
    if updates.state is UpdateState.READY and updates.changed_files:
        names = ", ".join(updates.changed_files[:5])
        more = len(updates.changed_files) - 5
        lines.append(
            f"Вы меняли файлы: {names}{f' и ещё {more}' if more > 0 else ''}. "
            "Они заменятся новыми, а ваши копии останутся в папке программы."
        )
    return "\n".join(lines)


class UpdateWindow(QWidget):
    def __init__(self, updates, focus, icon):
        super().__init__()
        self._updates = updates
        self._focus = focus
        self._agreed = False  # согласие прервать фокус-сессию
        self.setWindowTitle("Обновление FoxPet")
        self.setWindowIcon(icon)
        self.resize(520, 380)
        layout = QVBoxLayout(self)
        self.version_label = QLabel(f"Версия {updates.version}")
        font = self.version_label.font()
        font.setPointSize(round(font.pointSize() * 1.4))
        font.setBold(True)
        self.version_label.setFont(font)
        self.status_label, self.note_label = QLabel(), QLabel()
        for label in (self.status_label, self.note_label):
            label.setWordWrap(True)
        self.notes = QPlainTextEdit(readOnly=True)
        self.bar = QProgressBar()
        row = QHBoxLayout()
        self.check_button = QPushButton("Проверить обновления")
        self.check_button.clicked.connect(lambda: updates.check())
        self.update_button = QPushButton("Обновить")
        self.update_button.clicked.connect(self._update)
        self.cancel_button = QPushButton("Отменить")
        self.cancel_button.clicked.connect(lambda: updates.cancel())
        row.addWidget(self.check_button)
        row.addStretch()
        row.addWidget(self.cancel_button)
        row.addWidget(self.update_button)
        for widget in (self.version_label, self.status_label, self.bar, self.notes, self.note_label):
            layout.addWidget(widget, 1 if widget is self.notes else 0)  # описание занимает всё место
        layout.addStretch()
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
        dialog.setWindowTitle("Идёт фокус-сессия")
        dialog.setText("Обновление прервёт фокус-сессию, бонуса за неё не будет.")
        update = dialog.addButton("Обновить", QMessageBox.ButtonRole.AcceptRole)
        later = dialog.addButton("Позже", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(later)
        dialog.setEscapeButton(later)
        dialog.exec()
        return dialog.clickedButton() is update

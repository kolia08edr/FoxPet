"""Фокус-сессия на вкладке «Герой»: остаток времени и кнопка."""

from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QPushButton

from fox.core.focus import FocusStatus
from fox.core.text import format_clock, format_coins


def focus_hint(focus, who="Питомец", away=False):
    if focus.waiting:
        return "Таймер стоит: вас нет за ПК, открыты игра или видео для отдыха либо учёт на паузе."
    if focus.active:
        return f"{who} в походе, а сессия идёт." if away else f"{who} учится вместе с вами."
    if not focus.can_start:
        return "Учёт на паузе. Снимите паузу, чтобы начать."
    if focus.last_status is FocusStatus.DONE:
        return "Сессия закончена. Самое время отдохнуть!"
    if focus.last_status is FocusStatus.LOST:
        return "Прошлая сессия прервана: таймер слишком долго стоял."
    return f"За полную сессию: {format_coins(round(focus.coins))}."


class FocusBox(QGroupBox):
    def __init__(self, focus, who=lambda: "Питомец", away=lambda: False):
        """who() — как сейчас называть питомца, away() — в походе ли он."""
        super().__init__("Фокус-сессия")
        self._focus = focus
        self._who = who
        self._away = away
        row = QHBoxLayout(self)
        self.time_label = QLabel()
        font = self.time_label.font()
        font.setPointSize(font.pointSize() * 2)
        font.setBold(True)
        self.time_label.setFont(font)
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.button = QPushButton()
        self.button.clicked.connect(lambda: focus.toggle())
        row.addWidget(self.time_label)
        row.addWidget(self.hint_label, stretch=1)
        row.addWidget(self.button)
        focus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.time_label.setText(format_clock(self._focus.seconds_left))
        self.hint_label.setText(focus_hint(self._focus, self._who(), self._away()))
        self.button.setText("Остановить" if self._focus.active else "Начать")
        self.button.setEnabled(self._focus.active or self._focus.can_start)

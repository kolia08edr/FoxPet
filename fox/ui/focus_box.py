"""Фокус-сессия на вкладке «Герой»: одна строка с остатком времени и кнопкой."""

from PySide6.QtWidgets import QLabel, QPushButton

from fox.core.focus import FocusStatus
from fox.core.i18n import tr
from fox.core.text import format_clock, format_coins
from fox.ui.quiet import QuietRow, soften


def focus_state(focus, title, away=False):
    """(коротко для строки, подробно для подсказки)"""
    if focus.waiting:
        return tr("focus.waiting"), tr("focus.waiting_hint")
    if focus.active:
        text = tr("focus.active_away" if away else "focus.active", title=title)
        return text, ""
    if not focus.can_start:
        return tr("focus.paused"), tr("focus.paused_hint")
    if focus.last_status is FocusStatus.DONE:
        return tr("focus.done"), ""
    if focus.last_status is FocusStatus.LOST:
        return tr("focus.lost"), tr("focus.lost_hint")
    return tr("focus.reward", coins=format_coins(round(focus.coins))), ""


class FocusBox(QuietRow):
    def __init__(self, focus, title, away=lambda: False):
        """title() — как сейчас называть питомца, away() — в походе ли он."""
        self._focus = focus
        self._title = title
        self._away = away
        self.hint_label = soften(QLabel())
        self.button = QPushButton()
        super().__init__(tr("focus.title"), self.hint_label, button=self.button)
        self.time_label = QLabel()
        font = self.time_label.font()
        font.setPointSize(round(font.pointSize() * 1.4))
        font.setBold(True)
        self.time_label.setFont(font)
        self.row.insertWidget(1, self.time_label)
        self.button.clicked.connect(lambda: focus.toggle())
        focus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self, *_):
        focus = self._focus
        text, hint = focus_state(focus, self._title(), self._away())
        self.time_label.setText(format_clock(focus.seconds_left))
        self.hint_label.setText(text)
        self.setToolTip(hint)
        self.button.setText(tr("focus.stop" if focus.active else "focus.start"))
        self.button.setEnabled(focus.active or focus.can_start)

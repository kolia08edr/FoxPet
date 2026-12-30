"""Сундук дня на вкладке «Герой». Появляется рядом с уровнем, когда его можно открыть."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from fox.core.i18n import tr
from fox.core.text import format_duration
from fox.ui.blocks import soften


def chest_hint(daily):
    """Сколько осталось до сундука. Пусто, если сундуков нет или он уже ждёт."""
    ready, needed, given = daily.chest_state()
    if not needed or daily.chests:
        return ""
    if given:
        return tr("chest.opened")
    return tr("chest.progress", ready=format_duration(ready), needed=format_duration(needed))


class ChestBox(QWidget):
    def __init__(self, daily, open_chests):
        """open_chests() — открыть всё, что ждёт."""
        super().__init__()
        self._daily = daily
        self.text_label = soften(QLabel(tr("chest.title")))
        self.button = QPushButton()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        row.addWidget(self.text_label)
        row.addWidget(self.button)
        self.button.clicked.connect(lambda: open_chests())
        self.setToolTip(f"{tr('chest.ready')}.\n{tr('chest.hint')}")
        daily.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        chests = self._daily.chests
        self.setVisible(bool(chests))
        self.button.setText(tr("chest.open_all", n=chests) if chests > 1 else tr("button.open"))

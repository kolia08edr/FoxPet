"""Сундук дня на вкладке «Герой». Строка появляется, когда его можно открыть."""

from PySide6.QtWidgets import QLabel, QPushButton

from fox.core.i18n import tr
from fox.core.text import format_duration
from fox.ui.quiet import QuietRow


def chest_hint(daily):
    """Сколько осталось до сундука. Пусто, если сундуков нет или он уже ждёт."""
    ready, needed, given = daily.chest_state()
    if not needed or daily.chests:
        return ""
    if given:
        return tr("chest.opened")
    return tr("chest.progress", ready=format_duration(ready), needed=format_duration(needed))


class ChestBox(QuietRow):
    def __init__(self, daily, open_chests):
        """open_chests() — открыть всё, что ждёт."""
        self._daily = daily
        self.text_label = QLabel(tr("chest.ready"))
        self.button = QPushButton()
        super().__init__(tr("chest.title"), self.text_label, button=self.button)
        self.button.clicked.connect(lambda: open_chests())
        self.setToolTip(tr("chest.hint"))
        daily.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        chests = self._daily.chests
        self.setVisible(bool(chests))
        self.button.setText(tr("chest.open_all", n=chests) if chests > 1 else tr("button.open"))

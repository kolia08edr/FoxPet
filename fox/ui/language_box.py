"""Список языков программы."""

from PySide6.QtCore import Signal

from fox.core import i18n
from fox.ui.blocks import Choice


class LanguageBox(Choice):
    chosen = Signal(str)  # код языка, выбранного человеком

    def __init__(self):
        super().__init__()
        for code, name in i18n.languages().items():
            self.addItem(name, code)
        self.setCurrentIndex(self.findData(i18n.current()))
        self.activated.connect(self._choose)

    def _choose(self, index):
        if self.itemData(index) != i18n.current():
            self.chosen.emit(self.itemData(index))

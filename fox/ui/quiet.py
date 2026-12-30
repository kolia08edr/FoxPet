"""Спокойные детали вкладки «Герой»: строка с подписью и подсказка по щелчку."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolTip, QWidget

NAME_WIDTH = 104  # подписи строк стоят одна под другой


class HintLabel(QLabel):
    """Короткая надпись; подробности появляются при наведении и по щелчку."""

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.WhatsThisCursor)

    def mousePressEvent(self, event):
        QToolTip.showText(event.globalPosition().toPoint(), self.toolTip(), self)


class QuietRow(QWidget):
    """Строка «название — содержание — кнопка»."""

    def __init__(self, name, *content, button=None):
        super().__init__()
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(12)
        self.name_label = QLabel(name)
        self.name_label.setMinimumWidth(NAME_WIDTH)
        self.row.addWidget(self.name_label)
        for label in content:
            label.setWordWrap(True)  # длинная строка перенесётся, а не обрежется
            self.row.addWidget(label, stretch=1)
        if button:
            self.row.addWidget(button)

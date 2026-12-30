"""Спокойные детали вкладки «Герой»: тонкая полоса, строка с подписью и подсказка по щелчку."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QToolTip, QWidget

ACCENT = QColor("#e8772e")
NAME_WIDTH = 104  # подписи строк стоят одна под другой
BUTTON_WIDTH = 140


class ThinBar(QWidget):
    """Полоса без чисел: share от 0 до 1. Точные числа — в подсказке."""

    HEIGHT = 6

    def __init__(self):
        super().__init__()
        self.share = 0.0
        self.setFixedHeight(self.HEIGHT)
        self.setMinimumWidth(80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def show_share(self, share):
        share = min(max(share, 0.0), 1.0)
        if share != self.share:
            self.share = share
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        track = self.palette().color(QPalette.ColorRole.WindowText)
        track.setAlphaF(0.13)
        radius = self.height() / 2
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        if self.share:
            width = max(self.width() * self.share, self.height())
            painter.setBrush(ACCENT)
            painter.drawRoundedRect(QRectF(0, 0, width, self.height()), radius, radius)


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
            button.setMinimumWidth(BUTTON_WIDTH)
            self.row.addWidget(button)


def soften(label):
    """Приглушённый цвет для второстепенного, но подсказка у надписи остаётся."""
    label.setForegroundRole(QPalette.ColorRole.PlaceholderText)
    return label

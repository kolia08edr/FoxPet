"""Общие детали окон: блок вкладки, полоска с числами, галочка и поля ввода.

Всё, чего не умеет таблица стилей, рисуется здесь по Theme из fox/ui/theme.py.
"""

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QLabel, QProgressBar, QScrollArea, QSizePolicy, QSpinBox, QStyle,
    QStyleOptionButton, QTimeEdit, QVBoxLayout, QWidget,
)

from fox.ui import theme

MARGIN, GAP = 24, 14  # поля окна и промежуток между блоками
FRAME, SHINE, SEAM = 4, 3, 2  # рамка и светлая линия карточки, зазор между делениями полоски


def give_role(widget, role):
    """Роль из таблицы стилей: title, section, big, muted, plate, small."""
    widget.setProperty("role", role)
    return widget


def soften(label):
    """Приглушённый цвет для второстепенного, подсказка у надписи остаётся."""
    return give_role(label, "muted")


def hint_label(text=""):
    label = soften(QLabel(text))
    label.setWordWrap(True)
    return label


def paint_panel(painter, rect, color):
    """Блок со скруглением или с пиксельной рамкой, как велит стиль."""
    look = theme.current()
    painter.setPen(Qt.PenStyle.NoPen)
    if not look.frame:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(color))
        painter.drawRoundedRect(rect, look.card_radius, look.card_radius)
        return
    frame = QColor(look.frame)
    painter.fillRect(rect.adjusted(FRAME, 0, -FRAME, 0), frame)
    painter.fillRect(rect.adjusted(0, FRAME, 0, -FRAME), frame)
    inside = rect.adjusted(FRAME, FRAME, -FRAME, -FRAME)
    painter.fillRect(inside, QColor(color))
    painter.fillRect(QRectF(inside.left(), inside.top(), inside.width(), SHINE), QColor(look.shine))


class Card(QWidget):
    """Блок вкладки: карточка или раздел с линией сверху, смотря какой стиль."""

    def __init__(self, title=""):
        super().__init__()
        self._tight = False
        self.body = QVBoxLayout(self)
        self.body.setSpacing(10)
        self.title_label = None
        if title:
            self.title_label = give_role(QLabel(title), "section")
            self.body.addWidget(self.title_label)
        self._fit()

    def set_tight(self, tight):
        """В низком окне поля сверху и снизу меньше."""
        if tight != self._tight:
            self._tight = tight
            self._fit()

    def _fit(self):
        side, top, bottom = theme.current().padding
        if self._tight:
            top, bottom = round(top * 0.6), round(bottom * 0.6)
        self.body.setContentsMargins(side, top, side, bottom)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.StyleChange:
            self._fit()

    def paintEvent(self, event):
        look = theme.current()
        painter = QPainter(self)
        if not look.line:
            paint_panel(painter, QRectF(self.rect()), look.card)
        elif any(
            isinstance(other, Card) and other.isVisible() and other.y() < self.y()
            for other in self.parentWidget().children()
        ):
            painter.fillRect(0, 0, self.width(), 1, QColor(look.line))


class Page(QScrollArea):
    """Вкладка, которая прокручивается. Блоки кладут в layout self.column."""

    def __init__(self):
        super().__init__()
        content = give_role(QWidget(), "page")
        self.column = QVBoxLayout(content)
        self.column.setContentsMargins(MARGIN, GAP, MARGIN, MARGIN)
        self.column.setSpacing(GAP)
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)


class Bar(QProgressBar):
    """Полоска с числами. Текст виден и на заполненной, и на пустой части."""

    HEIGHT = 20

    def __init__(self, height=HEIGHT):
        super().__init__()
        self.setFixedHeight(height)
        self.setMinimumWidth(80)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        font = self.font()
        font.setPixelSize(12)
        font.setBold(True)
        self.setFont(font)
        self.setFormat("")

    @property
    def share(self):
        room = self.maximum() - self.minimum()
        return min(max((self.value() - self.minimum()) / room, 0.0), 1.0) if room else 0.0

    def show_share(self, share):
        """Без чисел: share от 0 до 1."""
        self.setRange(0, 1000)
        self.setValue(round(min(max(share, 0.0), 1.0) * 1000))

    def paintEvent(self, event):
        look = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        radius = min(look.radius, area.height() / 2)
        shape = QPainterPath()
        shape.addRoundedRect(area, radius, radius)
        painter.fillPath(shape, QColor(look.track))
        filled = QRectF(area)
        filled.setWidth(round(area.width() * self.share))
        if self.share:
            painter.save()
            painter.setClipPath(shape)
            if look.segment:
                step = look.segment + SEAM
                filled.setWidth(max(round(filled.width() / step), 1) * step)  # целые деления
                for left in range(0, int(filled.width()), step):
                    painter.fillRect(
                        QRectF(left, 0, look.segment, area.height()), QColor(look.accent)
                    )
            else:
                part = QPainterPath()
                part.addRoundedRect(filled, min(radius, filled.width() / 2), radius)
                painter.fillPath(part, QColor(look.accent))
            painter.restore()
        text = self.text()
        if not text:
            return
        if look.segment:  # тёмный контур, иначе буквы спорят с просветами между делениями
            painter.setPen(QColor(look.track))
            for x, y in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)):
                painter.drawText(area.translated(x, y), Qt.AlignmentFlag.AlignCenter, text)
        rest = QRectF(area)
        rest.setLeft(filled.right())
        for part, color in ((filled, look.on_accent), (rest, look.text)):
            painter.setClipRect(part)
            painter.setPen(QColor(color))
            painter.drawText(area, Qt.AlignmentFlag.AlignCenter, text)


class Check(QCheckBox):
    """Галочка. Квадрат красит таблица стилей, саму отметку рисуем поверх."""

    def paintEvent(self, event):
        super().paintEvent(event)
        look = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isChecked():
            option = QStyleOptionButton()
            self.initStyleOption(option)
            box = QRectF(self.style().subElementRect(
                QStyle.SubElement.SE_CheckBoxIndicator, option, self
            ))
            pen = QPen(QColor(look.on_accent if self.isEnabled() else look.muted), 2)
            painter.setPen(pen)
            painter.drawPolyline([
                box.topLeft() + QPointF(box.width() * x, box.height() * y)
                for x, y in ((0.26, 0.52), (0.43, 0.69), (0.75, 0.33))
            ])
        if self.property("ring"):
            painter.setPen(QPen(QColor(look.mark), 2))
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(1, 1, -1, -1), look.radius / 2, look.radius / 2
            )


def _arrow(widget, y, up=False):
    """Стрелка у правого края поля."""
    look = theme.current()
    painter = QPainter(widget)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(look.text if widget.isEnabled() else look.muted), 1.6))
    x, step = widget.width() - 13, -2 if up else 2
    painter.drawPolyline([QPointF(x - 4, y - step), QPointF(x, y + step), QPointF(x + 4, y - step)])


class Choice(QComboBox):
    """Список. Не меняет значение, когда вкладку прокручивают колесом."""

    def paintEvent(self, event):
        super().paintEvent(event)
        _arrow(self, self.height() / 2)

    def wheelEvent(self, event):
        event.ignore()


class _Arrows:
    def paintEvent(self, event):
        super().paintEvent(event)
        _arrow(self, self.height() / 2 - 5, up=True)
        _arrow(self, self.height() / 2 + 5)


class Number(_Arrows, QSpinBox):
    pass


class Clock(_Arrows, QTimeEdit):
    pass

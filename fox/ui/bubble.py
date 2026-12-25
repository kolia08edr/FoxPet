"""Облачко с репликой над лисёнком. Клик закрывает его."""

from collections import deque

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel

from fox.system import desktop

SHOW_MS = 6000
MS_PER_LETTER = 70  # длинную реплику держим дольше


class Bubble(QLabel):
    def __init__(self, pet_window):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setContentsMargins(14, 10, 14, 10)
        self.setStyleSheet("color: #3a2130; font-size: 10pt;")
        self._pet_window = pet_window
        self._queue = deque()
        self._chatting = False  # на экране реплика, которую можно прервать
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._next)
        pet_window.moved.connect(self._follow)
        pet_window.hidden.connect(self.clear_all)

    def say(self, text):
        """Важное сообщение: ждёт других важных, а болтовню прерывает."""
        self._queue.append(text)
        if self._chatting or not self.isVisible():
            self._next()

    def chat(self, text):
        """Реплика просто так. Если облачко занято, пропадает."""
        if not self.isVisible():
            self.say(text)
            self._chatting = True

    def clear_all(self):
        self._queue.clear()
        self._chatting = False
        self._timer.stop()
        self.hide()

    def _next(self):
        self._chatting = False
        if not self._queue:
            self.hide()
            return
        text = self._queue.popleft()
        self.setText(text)
        self.adjustSize()
        self.show()
        self._follow()
        self._timer.start(SHOW_MS + MS_PER_LETTER * len(text))

    def _follow(self):
        """Над лисёнком, но не за краем монитора."""
        if not self.isVisible():
            return
        pet = desktop.window_rect(int(self._pet_window.winId()))
        own = desktop.window_rect(int(self.winId()))
        center = (pet.left + pet.right) // 2
        work = desktop.work_area(center, (pet.top + pet.bottom) // 2)
        left = min(max(center - own.width // 2, work.left), work.right - own.width)
        top = pet.top - own.height
        if top < work.top:
            top = pet.bottom
        if (left, top) != (own.left, own.top):
            desktop.move_window(int(self.winId()), left, top)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#3a2130"), 2))
        painter.setBrush(QColor("#fff3e0"))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 10, 10)
        painter.end()
        super().paintEvent(event)

    def mousePressEvent(self, event):
        self._next()

"""Облачко с репликой над лисёнком. Клик закрывает его."""

import textwrap
from collections import deque

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel

from fox.system import desktop
from fox.ui import theme
from fox.ui.blocks import paint_panel

SHOW_MS = 6000
MS_PER_LETTER = 70  # длинную реплику держим дольше
CHAT_WIDTH = 34  # букв в строке реплики


class Offer(str):
    """Важное сообщение, на которое можно нажать: тогда выполнится action."""

    def __new__(cls, text, action):
        offer = super().__new__(cls, text)
        offer.action = action
        return offer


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
        self._pet_window = None
        self._queue = deque()
        self._current = None  # важное сообщение на экране
        self._chatting = False  # на экране реплика, которую можно прервать
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._next)
        self.attach(pet_window)

    def attach(self, pet_window):
        """Теперь говорит этот питомец. То, что ждёт своей очереди, скажет он же."""
        old = self._pet_window
        if pet_window is old:
            return
        if old is not None:
            old.moved.disconnect(self._follow)
            old.hidden.disconnect(self._pet_hidden)
            old.shown.disconnect(self._pet_shown)
        self._pet_window = pet_window
        pet_window.moved.connect(self._follow)
        pet_window.hidden.connect(self._pet_hidden)
        pet_window.shown.connect(self._pet_shown)
        if self._chatting:  # чужую реплику не подхватывает
            self._next()
        if self._pet_window.isVisible():
            self._follow() if self.isVisible() else self._next()

    def say(self, text):
        """Важное сообщение: ждёт других важных и самого лисёнка, а болтовню прерывает."""
        self._queue.append(text)
        if self._pet_window.isVisible() and (self._chatting or not self.isVisible()):
            self._next()

    def renew(self, old, text):
        """Важное сообщение вместо другого, которое начиналось с old и уже устарело."""
        for stale in [item for item in self._queue if item.startswith(old)]:
            self._queue.remove(stale)
        self._queue.appendleft(text)
        shown = self._current is not None and self._current.startswith(old)
        if self._pet_window.isVisible() and (shown or self._chatting or not self.isVisible()):
            self._next()

    def chat(self, text):
        """Реплика просто так. Если облачко занято или лисёнка не видно, пропадает."""
        if self._pet_window.isVisible() and not self.isVisible():
            self.say(textwrap.fill(text, CHAT_WIDTH))
            self._chatting = True
            self._current = None

    def _pet_hidden(self):
        """Из-за полного экрана важное ждёт, пока лисёнок покажется. Скрыли через трей — забываем."""
        waiting = [self._current] if self._current is not None else []
        waiting += self._queue
        self.clear_all()
        if not self._pet_window.hidden_by_user:
            self._queue.extend(waiting)

    def take(self):
        """Отдаёт важные сообщения, которые ещё ждут: питомец ушёл в поход."""
        waiting = list(self._queue)
        self.clear_all()
        return waiting

    def _pet_shown(self):
        if not self.isVisible():
            self._next()

    def clear_all(self):
        self._queue.clear()
        self._current = None
        self._chatting = False
        self._timer.stop()
        self.hide()

    def _next(self):
        self._chatting = False
        self._current = None
        if not self._queue or not self._pet_window.isVisible():
            self.hide()
            return
        text = self._current = self._queue.popleft()
        self.setText(text)
        self.adjustSize()
        self._place()  # до показа, чтобы не мелькнуть на другом мониторе поверх игры
        self.show()
        self._place()
        self._timer.start(SHOW_MS + MS_PER_LETTER * len(text))

    def _follow(self):
        if self.isVisible():
            self._place()

    def _place(self):
        """Над лисёнком, но не за краем монитора."""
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
        look = theme.current()
        if look.frame:
            paint_panel(painter, QRectF(self.rect()), look.card)
        else:
            # Контур виден на любом рабочем столе, и на светлом, и на тёмном.
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor(look.text if not look.dark else look.muted), 2))
            painter.setBrush(QColor(look.card))
            radius = look.radius
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), radius, radius)
        painter.end()
        super().paintEvent(event)

    def mousePressEvent(self, event):
        clicked = self._current
        self._next()
        if isinstance(clicked, Offer):
            clicked.action()

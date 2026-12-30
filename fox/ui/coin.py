"""Монетка, которую выкопал питомец: лежит рядом с ним, клик её забирает."""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from fox.system import desktop
from fox.ui.pet_window import PET_SIZE
from fox.ui.sprites import load_coin

SHARE = 8 / 32  # монетка нарисована в той же сетке, что и питомец: 8 точек из 32
ASIDE = 11 / 32  # где её середина на последнем кадре «find», от середины питомца
FRAME_MS = 300
WAIT_SECONDS = 20  # столько ждёт, пока курсор уйдёт с её места


class CoinWindow(QWidget):
    picked = Signal(int)  # сколько стоит
    missed = Signal(bool)  # пропала; True — её не успели увидеть, пусть найдёт ещё раз

    def __init__(self, pet_window, lie_seconds):
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        # Прозрачные точки вокруг монетки Windows пропускает для мыши.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(round(PET_SIZE * SHARE), round(PET_SIZE * SHARE))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pet_window = pet_window
        self._lie_seconds = lie_seconds
        self._value = 0  # 0 — монетки нет
        self._spot = None  # середина монетки и поверхность, на которой она лежит
        self._until = 0.0
        self._index = 0
        self._frames = {}
        self._timer = QTimer(self, interval=FRAME_MS)
        self._timer.timeout.connect(self._shine)
        self.watch(pet_window)

    def watch(self, pet_window):
        pet_window.scanned.connect(self.check)
        pet_window.hidden.connect(self.check)

    @property
    def waiting(self):
        """Лежит или вот-вот ляжет."""
        return bool(self._value)

    def drop(self, value, pet_window=None):
        """Кладёт монетку туда, где она на рисунке. pet_window — кто её выкопал."""
        self._pet_window = pet_window or self._pet_window
        pet = self._pet_window.pet
        size = self._pet_window.pixels()
        self._value = value
        self._spot = pet.x + pet.facing * ASIDE * size, pet.y, pet.platform
        self._until = time.monotonic() + WAIT_SECONDS
        self.check()

    def check(self):
        """Пропадает, если вышло время, питомца спрятали или окно под монеткой ушло."""
        if not self._value:
            return
        x, y, platform = self._spot
        if not self._pet_window.isVisible() or platform not in self._pet_window.pet.platforms:
            self._vanish(again=True)
        elif time.monotonic() >= self._until:
            self._vanish(again=not self.isVisible())
        elif not self.isVisible() and not self._under_cursor(x, y):
            self._until = time.monotonic() + self._lie_seconds
            self._move()
            self.show()
            self._move()  # на другом мониторе может быть другой масштаб
            self._timer.start()

    def _under_cursor(self, x, y):
        """Не ложится под курсор, чтобы не поймать щелчок, который был не для неё."""
        cursor, size = desktop.visible_cursor(), self._pet_window.pixels() * SHARE
        return cursor is not None and abs(cursor[0] - x) < size and -size < y - cursor[1] < 2 * size

    def _move(self):
        x, y, _ = self._spot
        hwnd = int(self.winId())
        rect = desktop.window_rect(hwnd)
        desktop.move_window(hwnd, round(x - rect.width / 2), round(y - rect.height))

    def _shine(self):
        self._index += 1
        self.update()

    def _take(self):
        self._value, value = 0, self._value
        self._timer.stop()
        self.hide()
        return value

    def _vanish(self, again):
        self._take()
        self.missed.emit(again)

    def paintEvent(self, event):
        ratio = self.devicePixelRatioF()
        if ratio not in self._frames:
            self._frames[ratio] = load_coin(round(self.width() * ratio))
            for frame in self._frames[ratio]:
                frame.setDevicePixelRatio(ratio)
        frames = self._frames[ratio]
        QPainter(self).drawPixmap(0, 0, frames[self._index % len(frames)])

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._value:
            self.picked.emit(self._take())

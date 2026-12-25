"""Прозрачное окно с питомцем поверх остальных окон."""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fox.core.character import CursorPlay
from fox.core.items import Look
from fox.core.pet import Motion, State
from fox.core.surfaces import build_platforms, has_fullscreen
from fox.system import desktop
from fox.ui.sprites import load_animations

PET_SIZE = 96  # логических пикселей
MOVE_MS = 33
SCAN_MS = 500
HIDDEN_SCAN_MS = 1500
MAX_STEP = 0.1  # после сна ПК питомец не должен «прожить» всё пропущенное время
MIN_EDGE = 120  # короче этого край окна не годится для прогулки


class PetWindow(QWidget):
    clicked = Signal()
    moved = Signal()
    hidden = Signal()

    def __init__(self, pet, look=Look(), play=None):
        """play — CursorPlay, если лисёнок умеет ловить курсор."""
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        # Полностью прозрачные точки такого окна Windows сама пропускает для мыши.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFixedSize(PET_SIZE, PET_SIZE)
        self.setWindowTitle("Лисёнок")

        self.pet = pet
        self._play = play
        self.hidden_by_user = False
        self.hidden_by_fullscreen = False
        self._look = look
        self._pixmaps = {}
        self._shown = None  # что нарисовано: состояние, кадр, сторона
        self._position = None
        self._state = None
        self._state_time = 0.0
        self._last_tick = time.monotonic()
        self._press = None  # курсор и питомец в момент нажатия

        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._tick)
        self._scan_timer = QTimer(self, interval=SCAN_MS)
        self._scan_timer.timeout.connect(self.scan)

    def start(self):
        self._scan_timer.start()
        self.scan()
        self._refresh_visibility()

    def set_hidden_by_user(self, hidden):
        """Полный экран отслеживаем и у скрытого питомца: от него зависят уведомления."""
        self.hidden_by_user = hidden
        self.scan()
        self._refresh_visibility()

    # --- окружение --------------------------------------------------------

    def scan(self):
        """Смотрит, какие окна открыты, и прячет питомца при полном экране."""
        monitors, windows = desktop.monitors(), desktop.windows()
        self._set_fullscreen(has_fullscreen(monitors, windows))
        hidden = self.hidden_by_fullscreen or self.hidden_by_user
        interval = HIDDEN_SCAN_MS if hidden else SCAN_MS
        if self._scan_timer.interval() != interval:
            self._scan_timer.setInterval(interval)
        if hidden or not monitors:
            return
        height = desktop.window_rect(int(self.winId())).height
        self.pet.set_platforms(build_platforms(monitors, windows, height, MIN_EDGE))
        if self.isVisible():
            self._watch_cursor()
            self._tick()

    def fullscreen_now(self):
        """Проверяет сразу, не дожидаясь очередного scan()."""
        self._set_fullscreen(has_fullscreen(desktop.monitors(), desktop.windows()))
        return self.hidden_by_fullscreen

    def _set_fullscreen(self, fullscreen):
        if fullscreen != self.hidden_by_fullscreen:
            self.hidden_by_fullscreen = fullscreen
            self._refresh_visibility()

    def _refresh_visibility(self):
        visible = not (self.hidden_by_user or self.hidden_by_fullscreen)
        if visible == self.isVisible():
            return
        if visible:
            self._last_tick = time.monotonic()
            self.show()
            self._position = None
            self._tick()
        else:
            self._cancel_drag()
            self._timer.stop()
            self.hide()
            self.hidden.emit()

    def set_look(self, look):
        self._look = look
        self._pixmaps = {}
        self.update()

    # --- анимация ---------------------------------------------------------

    def _animations(self):
        """Спрайты под масштаб текущего монитора, чтобы пиксели оставались чёткими."""
        ratio = self.devicePixelRatioF()
        if ratio not in self._pixmaps:
            animations = load_animations(round(PET_SIZE * ratio), self._look)
            for animation in animations.values():
                for pixmap in animation.right + animation.left:
                    pixmap.setDevicePixelRatio(ratio)
            self._pixmaps[ratio] = animations
        return self._pixmaps[ratio]

    def _tick(self):
        now = time.monotonic()
        dt = min(now - self._last_tick, MAX_STEP if self.pet.moving else 5.0)
        self._last_tick = now
        if self.pet.state is State.CATCH:
            self.pet.aim(desktop.cursor_position()[0], self._gap())
        self.pet.update(dt)
        self._state_time += dt
        if self.pet.state is not self._state:
            self._state, self._state_time = self.pet.state, 0.0

        animation = self._animations()[self.pet.state.value]
        elapsed_ms = int(self._state_time * 1000)
        shown = (self.pet.state, elapsed_ms // animation.frame_ms, self.pet.facing)
        if shown != self._shown:
            self._shown = shown
            self.update()
        self._place()
        # Стоя на месте, просыпаемся только к следующему кадру.
        wait = MOVE_MS if self.pet.moving else animation.frame_ms - elapsed_ms % animation.frame_ms
        self._timer.start(max(wait, 15))

    def _place(self):
        hwnd = int(self.winId())
        rect = desktop.window_rect(hwnd)
        position = (round(self.pet.x - rect.width / 2), round(self.pet.y - rect.height))
        if position != self._position or (rect.left, rect.top) != position:
            self._position = position
            desktop.move_window(hwnd, *position)
            self.moved.emit()

    def paintEvent(self, event):
        if self._shown is None:
            return
        state, index, facing = self._shown
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._animations()[state.value].frame(index, facing))

    # --- игра с курсором --------------------------------------------------

    def _gap(self):
        return desktop.window_rect(int(self.winId())).width * CursorPlay.GAP

    def _watch_cursor(self):
        if self._play is None or self._press is not None:
            return
        cursor, seconds = desktop.cursor_position(), time.monotonic()
        size = desktop.window_rect(int(self.winId())).height
        if self._play.wants(seconds, cursor, (self.pet.x, self.pet.y), size):
            if self.pet.play(cursor[0], self._gap()):
                self._play.started(seconds)

    # --- мышь -------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = (desktop.cursor_position(), (self.pet.x, self.pet.y))

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        (start_x, start_y), (pet_x, pet_y) = self._press
        x, y = desktop.cursor_position()
        dx, dy = x - start_x, y - start_y
        if self.pet.motion is not Motion.DRAG:
            if abs(dx) + abs(dy) < QApplication.startDragDistance():
                return
            self.pet.grab()
        self.pet.drag_to(pet_x + dx, pet_y + dy)
        self._place()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        self._press = None
        if self.pet.motion is Motion.DRAG:
            self.pet.release()
        else:
            self.pet.cheer()
            self.clicked.emit()
        self._last_tick = time.monotonic()
        self._tick()

    def _cancel_drag(self):
        self._press = None
        self.pet.release()

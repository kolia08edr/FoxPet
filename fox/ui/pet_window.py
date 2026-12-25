"""Прозрачное окно с питомцем поверх остальных окон."""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fox.core.character import CursorPlay
from fox.core.items import Look
from fox.core.pet import Motion, State
from fox.core.screens import Action, ScreenWatch, View
from fox.core.surfaces import build_platforms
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
    shown = Signal()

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
        self.hidden_by_fullscreen = False  # на его мониторе полный экран
        self._screens = ScreenWatch()
        self._view = View()
        self._look = look
        self._pixmaps = {}
        self._drawn = None  # что нарисовано: состояние, кадр, сторона
        self._position = None
        self._state = None
        self._state_time = 0.0
        self._last_tick = time.monotonic()
        self._press = None  # курсор и питомец в момент нажатия
        self._busy_at_grab = set()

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
        if hidden:
            self.hidden.emit()  # он мог быть уже спрятан из-за полного экрана

    # --- окружение --------------------------------------------------------

    def scan(self):
        """Смотрит, какие окна открыты, и уводит питомца с монитора, занятого полным экраном."""
        self._observe()
        hidden = self.hidden_by_fullscreen or self.hidden_by_user
        rarely = self.hidden_by_user or self._view.action is Action.HIDE
        interval = HIDDEN_SCAN_MS if rarely else SCAN_MS
        if self._scan_timer.interval() != interval:
            self._scan_timer.setInterval(interval)
        if hidden or not self._view.monitors:
            return
        self.pet.set_platforms(self._platforms())
        if self.isVisible():
            self._watch_cursor()
            self._tick()

    def fullscreen_now(self):
        """Занят ли хоть один монитор. Проверяет сразу, не дожидаясь очередного scan()."""
        self._observe()
        return bool(self._view.busy)

    def can_tell(self):
        """Можно ли показать важное сообщение: у лисёнка есть место, где не идёт полный экран."""
        if not self.fullscreen_now():
            return True
        return bool(self._view.allowed) and not self.hidden_by_user

    def _observe(self, dropped=False):
        """dropped — питомца только что отпустили: с занятого монитора он уходит сразу."""
        self._view = view = self._screens.update(
            desktop.monitors(), desktop.windows(), self.pet.x, self.pet.y, time.monotonic(),
        )
        if view.busy:
            self.pet.calm()
        started = view.home in view.busy and view.home.key not in self._busy_at_grab
        if self.pet.motion is Motion.DRAG and not started:
            return  # его держат в руке, а игра под ним началась раньше
        stays = view.action is Action.STAY
        leaves = view.action is Action.MOVE or (dropped and view.action is Action.WAIT)
        if leaves and not self.hidden_by_user:
            self._move_to_free_monitor()
            stays = True
        self._set_fullscreen(not stays)

    def _platforms(self):
        view = self._view
        return build_platforms(
            view.places(PET_SIZE), view.windows, view.headroom(PET_SIZE), MIN_EDGE
        )

    def _move_to_free_monitor(self):
        self._cancel_drag()
        entry = self._view.entry(self.pet.x, PET_SIZE)
        self.pet.run_in(self._platforms(), entry.x, entry.y, entry.facing)
        if self.isVisible():
            self._place()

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
            self._position = None
            self._place()  # до показа, чтобы не мелькнуть на старом месте поверх игры
            self.show()
            self._position = None
            self._tick()
            self.shown.emit()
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
        if shown != self._drawn:
            self._drawn = shown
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
        if self._drawn is None:
            return
        state, index, facing = self._drawn
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._animations()[state.value].frame(index, facing))

    # --- игра с курсором --------------------------------------------------

    def _gap(self):
        return desktop.window_rect(int(self.winId())).width * CursorPlay.GAP

    def _watch_cursor(self):
        if self._play is None or self._press is not None or self._view.busy:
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
            self._busy_at_grab = {m.key for m in self._view.busy}
            self.pet.grab()
        self.pet.drag_to(pet_x + dx, pet_y + dy)
        self._place()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        self._press = None
        if self.pet.motion is Motion.DRAG:
            self._busy_at_grab = set()
            self.pet.release()
            self._drop()
        else:
            self.pet.cheer()
            self.clicked.emit()
        if self.isVisible():
            self._last_tick = time.monotonic()
            self._tick()

    def _drop(self):
        """Отпустили: на занятом мониторе не остаётся, у края занятого не выглядывает на него."""
        self._observe(dropped=True)
        if self.hidden_by_fullscreen or not self._view.monitors:
            return
        for place in self._view.places(PET_SIZE):
            if place.bounds == self._view.home.bounds and self.pet.motion is Motion.FALL:
                self.pet.x = min(max(self.pet.x, place.work.left), place.work.right)
        self.pet.set_platforms(self._platforms())

    def _cancel_drag(self):
        self._press = None
        self.pet.release()

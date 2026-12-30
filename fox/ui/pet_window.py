"""Прозрачное окно с питомцем поверх остальных окон."""

import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QWidget

from fox.core.character import Topic
from fox.core.items import Look
from fox.core.pair import no_room
from fox.core.pet import Motion, Prey, State
from fox.core.screens import Action, ScreenWatch, View
from fox.core.surfaces import build_platforms
from fox.core.touch import shaking, stroking
from fox.system import desktop, mouse
from fox.ui.sprites import load_animations

PET_SIZE = 96  # логических пикселей
MOVE_MS = 33
SCAN_MS = 500
HIDDEN_SCAN_MS = 1500
MAX_STEP = 0.1  # после сна ПК питомец не должен «прожить» всё пропущенное время
CHEST_PAUSE = 600  # секунд до того, как он принесёт неоткрытый сундук ещё раз
FIND_PAUSE = 60  # не дали выкопать монетку — попробует не раньше
MIN_EDGE = 120  # короче этого край окна не годится для прогулки
SCRUFF = 0.2  # на какой доле высоты картинки загривок, за который его держат
HOLD_HALF = 0.05  # за столько секунд загривок проходит полпути до курсора
HEADPHONES, BELL = "headphones", "bell"  # вещи, которые оживают; id из balance.toml


class PetWindow(QWidget):
    clicked = Signal()
    moved = Signal()
    hidden = Signal()
    shown = Signal()
    touched = Signal(object)  # Topic: взяли, потрясли, уронили, погладили, разбудили
    jingled = Signal()  # идёт с колокольчиком
    left = Signal()  # ушёл в поход, на экране пусто
    scanned = Signal()  # картина окон обновилась
    dug = Signal()  # выкопал монетку
    chest_clicked = Signal()

    def __init__(self, pet, look=Look(), play=None, boredom=None, bell_pause=0.0,
                 look_around=None):
        """play — CursorPlay, если питомец умеет охотиться на курсор; boredom — если умеет скучать.

        bell_pause — сколько секунд колокольчик молчит после звона. look_around() — мониторы и
        окна; у двоих питомцев она общая.
        """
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
        self.setWindowTitle("FoxPet")

        self.pet = pet
        self._play = play
        self._boredom = boredom
        self._bell_pause = bell_pause
        self._look_around = look_around or (lambda: (desktop.monitors(), desktop.windows()))
        self.guest = False  # это второй питомец: в тесноте уступает место первому
        self._next_jingle = 0.0
        self._paused = False
        self._may_leave_book = False
        self.hidden_by_user = False
        self.hidden_by_fullscreen = False  # на его мониторе полный экран
        self.away = False  # он в походе
        self.find_due = lambda: False  # пора ли выкопать монетку
        self._find_at = 0.0
        self._chest_at = None  # когда принести сундук; None — его нет
        self._returning = False  # поход закончен, ждёт, когда можно войти
        self._frame = None  # уходит или входит: за границами этого монитора его не рисуем
        self._mouse = mouse.MouseWatch(self.calm)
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
        self._hold = None  # где лапы относительно курсора, пока его держат
        self._stroking, self._shaking = stroking(), shaking()
        self.setMouseTracking(True)  # Windows сообщает о курсоре, только когда он над лисёнком
        self._busy_at_grab = set()

        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._tick)
        self._scan_timer = QTimer(self, interval=SCAN_MS)
        self._scan_timer.timeout.connect(self.scan)

    def start(self):
        self._scan_timer.start()
        self.scan()
        self._refresh_visibility()

    def leave_screen(self):
        """Этого питомца больше нет на экране, и следить ему не за чем."""
        self.hidden_by_user = True
        self._refresh_visibility()
        self._scan_timer.stop()

    def appear(self, x, y):
        """Появляется там, где скажут, даже если ещё не вернулся из похода."""
        self._returning = self.away = False
        self._frame = None
        self.pet.appear(x, y)
        self._position = None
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
        if self._returning:
            self._come_home()
        hidden = self.hidden_by_fullscreen or self.hidden_by_user or self.away
        rarely = self.hidden_by_user or self.away or self._view.action is Action.HIDE
        interval = HIDDEN_SCAN_MS if rarely else SCAN_MS
        if self._scan_timer.interval() != interval:
            self._scan_timer.setInterval(interval)
        if hidden or not self._view.monitors:
            return
        self.pet.set_platforms(self._platforms())
        if self.isVisible():
            self._mind_the_cursor()
            if not self.pet.resting:
                self._watch_cursor()
            self._bring()
            if not self.pet.resting:
                self._amuse()
            self._tick()
            self._jingle()
            self.scanned.emit()

    def _mind_the_cursor(self):
        """Вдвоём питомцы занимают больше места, поэтому обходят курсор и место ввода."""
        if self.pet.neighbour is not None:
            points = desktop.visible_cursor(), desktop.caret_position()
            self.pet.keep_off = tuple(point for point in points if point)

    def set_paused(self, paused):
        """Пока учёт на паузе, занятий от скуки нет."""
        self._paused = paused
        if paused:
            self.calm()

    def set_may_leave_book(self, allowed):
        """Обычная учёба: изредка можно отвлечься от книги. В фокус-сессии нельзя."""
        self._may_leave_book = allowed

    def calm(self):
        """Прерывает игру или занятие от скуки сразу, не дожидаясь следующего кадра."""
        if self.pet.calm() and self.isVisible():
            self._tick()

    def fullscreen_now(self):
        """Занят ли хоть один монитор. Проверяет сразу, не дожидаясь очередного scan()."""
        self._observe()
        return bool(self._view.busy)

    def can_tell(self):
        """Можно ли показать важное сообщение: у лисёнка есть место, где не идёт полный экран."""
        if not self.fullscreen_now():
            return True
        return bool(self._view.allowed) and not self.hidden_by_user and not self.away

    def _observe(self, dropped=False):
        """dropped — питомца только что отпустили: с занятого монитора он уходит сразу."""
        x = self.pet.x
        if self._frame:  # пока он за краем, его место всё равно на этом мониторе
            x = min(max(x, self._frame.left), self._frame.right - 1)
        self._view = view = self._screens.update(
            *self._look_around(), x, self.pet.y, time.monotonic(),
        )
        if self.away:
            return
        if view.action is not Action.STAY:
            self.pet.calm()
            if self.pet.leaving:  # провожать его взглядом уже некому
                self._gone()
                return
        started = view.home in view.busy and view.home.key not in self._busy_at_grab
        if self.pet.motion is Motion.DRAG and not started:
            return  # его держат в руке, а игра под ним началась раньше
        if self.guest and view.allowed and no_room(view.places(PET_SIZE), self._size()):
            self._set_fullscreen(True)  # двоим здесь не поместиться
            return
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
        self._frame = None
        entry = self._view.entry(self.pet.x, PET_SIZE)
        self.pet.run_in(self._platforms(), entry.x, entry.y, entry.facing)
        if self.isVisible():
            self._place()

    def _set_fullscreen(self, fullscreen):
        if fullscreen != self.hidden_by_fullscreen:
            self.hidden_by_fullscreen = fullscreen
            self._refresh_visibility()

    def _refresh_visibility(self):
        visible = not (self.hidden_by_user or self.hidden_by_fullscreen or self.away)
        if visible == self.isVisible():
            return
        if visible:
            self._last_tick = time.monotonic()
            if self._boredom:
                self._boredom.postpone(self._last_tick)
            self._position = None
            self._place()  # до показа, чтобы не мелькнуть на старом месте поверх игры
            self.show()
            self._position = None
            self._tick()
            self.shown.emit()
        else:
            self._cancel_drag()
            self.pet.calm()
            self._timer.stop()
            self._mouse.stop()
            self.hide()
            self.hidden.emit()
            if self.pet.leaving:
                self._gone()

    # --- поход ------------------------------------------------------------

    def depart(self):
        """Уходит за край экрана. Если его и так не видно, пропадает сразу."""
        self._returning = False
        if self.away:
            return
        self._cancel_drag()
        door = self._view.door(self.pet.x, PET_SIZE) if self.isVisible() else None
        if door is None:
            self._gone()
            return
        self._frame = door.bounds
        self.pet.leave(door.outside, door.side)
        self._tick()

    def _gone(self):
        self.pet.stay()
        self._frame = None
        self.away = True
        self._refresh_visibility()
        self._scan_timer.setInterval(HIDDEN_SCAN_MS)
        self.left.emit()

    def come_back(self):
        """Возвращается, как только найдётся монитор без полного экрана."""
        if not self.away:  # не успел уйти
            self.pet.stay()
            self._frame = None
            return
        self._returning = True
        self.scan()

    @property
    def at_home(self):
        """Уже вошёл, а не только собирается."""
        return not self.away and self._frame is None

    def _come_home(self):
        if self._view.action in (Action.HIDE, Action.WAIT) and not self.hidden_by_user:
            return
        door = self._view.door(self.pet.x, PET_SIZE)
        if door is None:
            return
        self._returning = self.away = self.hidden_by_fullscreen = False
        if self.hidden_by_user:  # увидят его, когда покажут, поэтому без сцены
            self.pet.run_in(self._platforms(), door.inside, door.y, -door.side)
            return
        self._frame = door.bounds
        self.pet.come_in(self._platforms(), door.outside, door.y, -door.side, door.inside)
        self._refresh_visibility()

    def set_look(self, look):
        self._look = look
        self._pixmaps = {}
        if self.pet.state is State.MUSIC and look.hat != HEADPHONES:
            self.calm()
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
        if self.pet.hunting:
            self._follow_cursor()
        pulling = self.pet.motion is Motion.DRAG and self._hold is not None and self._pull(dt)
        flying = self.pet.state is State.FLY
        self.pet.update(dt)
        landed = flying and self.pet.motion is Motion.GROUND
        dug, self.pet.found = self.pet.found, False
        self._state_time += dt
        if self.pet.state is not self._state:
            self._state, self._state_time = self.pet.state, 0.0
        if self.pet.gone:
            self._gone()
            return
        if self._frame and self.pet.state is not State.HIKE and not self.pet.leaving:
            self._frame = None  # уже дома
            self.update()
        self._mouse.start() if self.pet.hunting else self._mouse.stop()

        animation = self._animations()[self.pet.state.value]
        elapsed_ms = int(self._state_time * 1000)
        index = elapsed_ms // animation.frame_ms
        shown = (self.pet.state, index, self.pet.facing, self.pet.pose)
        if shown != self._drawn or self._frame:
            self._drawn = shown
            self.update()
        self._place()
        # Стоя на месте, просыпаемся только к следующему кадру.
        moving = pulling or self.pet.moving
        wait = MOVE_MS if moving else animation.frame_ms - elapsed_ms % animation.frame_ms
        if self.pet.hunting:  # чтобы сразу заметить курсор и нажатую кнопку
            wait = min(wait, MOVE_MS)
        self._timer.start(max(wait, 15))
        if landed:
            self.touched.emit(Topic.LANDED)
        if dug:
            self.dug.emit()

    def _place(self):
        hwnd = int(self.winId())
        rect = desktop.window_rect(hwnd)
        position = (round(self.pet.x - rect.width / 2), round(self.pet.y - self.pet.lift - rect.height))
        if position != self._position or (rect.left, rect.top) != position:
            self._position = position
            desktop.move_window(hwnd, *position)
            self.moved.emit()

    def paintEvent(self, event):
        if self._drawn is None:
            return
        state, index, facing, pose = self._drawn
        painter = QPainter(self)
        if self._frame:
            left = self._position[0] if self._position else round(self.pet.x) - self.width() // 2
            ratio = self.devicePixelRatioF()
            painter.setClipRect(QRectF(
                (self._frame.left - left) / ratio, 0, self._frame.width / ratio, self.height()
            ))
        painter.drawPixmap(0, 0, self._animations()[state.value].frame(index, facing, pose))

    # --- игра с курсором --------------------------------------------------

    def _prey(self):
        """Курсор как добыча. None, если его не видно или он на другом мониторе.

        Во время игры на весь экран на соседнем мониторе курсор обычно принадлежит ей.
        """
        cursor, home = desktop.visible_cursor(), self._view.home
        if cursor is None or home is None:
            return None
        bounds = home.bounds
        if not (bounds.left <= cursor[0] < bounds.right and bounds.top <= cursor[1] < bounds.bottom):
            return None
        return Prey(*cursor, self._size(), home.work.top)

    def _follow_cursor(self):
        prey = self._prey()
        if mouse.pressed() or (prey and self.pet.touches(prey)):
            self.pet.calm()
        else:
            self.pet.aim(prey)

    def _watch_cursor(self):
        if self._play is None or self._press is not None:
            return
        prey, seconds = self._prey(), time.monotonic()
        cursor = (prey.x, prey.y) if prey else None
        reading = self.pet.state is State.STUDY
        wants = self._play.wants(
            seconds, cursor, (self.pet.x, self.pet.y), self._size(), reading
        )
        if wants and not mouse.pressed() and self.pet.play(prey, self._may_leave_book):
            self._play.started(seconds)
            self._last_tick = seconds  # чтобы рисунки и время сцены шли вровень

    # --- скука и вещи -----------------------------------------------------

    def set_chest(self, waiting, delay=0.0):
        """Есть ли неоткрытый сундук. Новый он принесёт через delay секунд."""
        if not waiting:
            self._chest_at = None
        elif self._chest_at is None or delay:
            self._chest_at = time.monotonic() + delay

    def _bring(self):
        """Приносит сундук или копает монетку, если ничем не занят. В фокус-сессии — нет."""
        if self._press is not None or self._paused:
            return
        seconds = time.monotonic()
        if self._chest_at is not None and seconds >= self._chest_at:
            if self.pet.offer_chest(self._may_leave_book):
                self._chest_at = seconds + CHEST_PAUSE
                self._last_tick = seconds
            return
        reading = self.pet.state is State.STUDY
        if seconds < self._find_at or reading and not self._may_leave_book:
            return
        if self.find_due() and self.pet.amuse(State.FIND, self._size() / 2):
            self._find_at = seconds + FIND_PAUSE
            self._last_tick = seconds

    def open_chest(self):
        """Сундук открыли щелчком или в окне."""
        self.set_chest(False)
        if self.at_home:
            self.pet.open_chest()
            if self.isVisible():
                self._last_tick = time.monotonic()
                self._tick()

    def _amuse(self):
        if self._boredom is None or self._press is not None:
            return
        seconds = time.monotonic()
        if self._paused:
            self._boredom.postpone(seconds)
            return
        half = self._size() / 2
        state = self._boredom.pick(
            seconds, self.pet, half, self._look.hat == HEADPHONES, self._may_leave_book
        )
        if state and self.pet.amuse(state, half):
            self._last_tick = seconds  # чтобы рисунки и время занятия шли вровень

    def _jingle(self):
        walking = self.pet.motion is Motion.GROUND and self.pet.state is State.WALK
        if not walking or self._look.thing != BELL or self._view.busy:
            return
        seconds = time.monotonic()
        if seconds >= self._next_jingle:
            self._next_jingle = seconds + self._bell_pause
            self.jingled.emit()

    # --- мышь -------------------------------------------------------------

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.calm()
            self._press = (desktop.cursor_position(), (self.pet.x, self.pet.y))

    def mouseMoveEvent(self, event):
        if self._press is None:
            if event.buttons() == Qt.MouseButton.NoButton:
                self._feel_stroke()
            return
        (start_x, start_y), (pet_x, pet_y) = self._press
        x, y = desktop.cursor_position()
        dx, dy = x - start_x, y - start_y
        if self.pet.motion is not Motion.DRAG:
            if abs(dx) + abs(dy) < QApplication.startDragDistance():
                return
            self._busy_at_grab = {m.key for m in self._view.busy}
            self._hold = pet_x - start_x, pet_y - start_y
            self._shaking.reset()
            self.pet.grab()
            self._last_tick = time.monotonic()
            self._timer.start(MOVE_MS)
            self.touched.emit(Topic.HELD)
        self.pet.drag_to(x + self._hold[0], y + self._hold[1])
        self._place()
        if self._shaking.move(time.monotonic(), (x, y), self._size()) and self.pet.shake():
            self.touched.emit(Topic.SHAKEN)
        if self._timer.remainingTime() > MOVE_MS:  # висел неподвижно, а теперь качнётся
            self._last_tick = time.monotonic()
            self._timer.start(MOVE_MS)

    def pixels(self):
        """Рост питомца в пикселях его монитора."""
        return self._size()

    def _size(self):
        return desktop.window_rect(int(self.winId())).height

    def _pull(self, dt):
        """Плавно подтягивает загривок к курсору. False, когда уже подтянул."""
        across, down = self._hold
        target = self._size() * (1 - SCRUFF)
        left = 0.5 ** (dt / HOLD_HALF)
        across, down = across * left, target + (down - target) * left
        close = abs(across) < 1 and abs(down - target) < 1
        self._hold = (0, target) if close else (across, down)
        x, y = desktop.cursor_position()
        self.pet.drag_to(x + self._hold[0], y + self._hold[1])
        return not close

    def _feel_stroke(self):
        now = time.monotonic()
        if not self._stroking.move(now, desktop.cursor_position(), self._size()):
            return
        state = self.pet.stroke()
        if state is None:
            return
        self._last_tick = now
        self._tick()
        self.touched.emit(Topic.PETTED if state is State.PETTED else Topic.WOKEN)

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        self._press = None
        self._stroking.reset()
        woken = False
        if self.pet.motion is Motion.DRAG:
            self._busy_at_grab = set()
            self.pet.release(self._size())
            self._drop()
        elif self.pet.state in (State.CHEST, State.TREASURE):
            if self.pet.state is State.CHEST:
                self.chest_clicked.emit()
        else:
            woken = self.pet.poke()
            self.clicked.emit()
        if self.isVisible():
            self._last_tick = time.monotonic()
            self._tick()
        if woken:
            self.touched.emit(Topic.WOKEN)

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
        self._stroking.reset()
        if self.pet.motion is Motion.DRAG:
            self.pet.release(self._size())

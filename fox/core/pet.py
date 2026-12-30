"""Поведение питомца: что он делает и где находится. Без Qt и Windows."""

import math
import random
from dataclasses import dataclass
from enum import Enum

from fox.core.sleep import Naps
from fox.core.surfaces import FLOOR_ID


class State(str, Enum):
    STAND = "stand"
    WALK = "walk"
    SLEEP = "sleep"
    STUDY = "study"
    YAWN = "yawn"
    HAPPY = "happy"
    SAD = "sad"
    STRETCH = "stretch"
    HANG = "hang"  # держат за шкирку
    HANG_DIZZY = "hang_dizzy"  # держат после тряски
    FLY = "fly"  # отпустили высоко
    SHAKE = "shake"  # отряхивается
    DIZZY = "dizzy"
    PETTED = "petted"
    GRUMBLE = "grumble"  # разбудили
    TAIL = "tail"  # гоняется за хвостом
    DIG = "dig"
    SNEEZE = "sneeze"
    BUTTERFLY = "butterfly"
    MUSIC = "music"  # качает головой в наушниках
    # Игра с курсором, по порядку.
    NOTICE = "notice"  # заметил: уши вверх, знак над головой
    STALK = "stalk"  # крадётся
    POISE = "poise"  # припал к земле перед прыжком
    CATCH = "catch"  # прыгает, а панда тянется лапой
    PROUD = "proud"  # поймал и доволен
    FLOP = "flop"  # промахнулся, плюхнулся и оглядывается
    WATCH = "watch"  # курсор ушёл: провожает взглядом
    LOUNGE = "lounge"  # передумал и лёг
    HIKE = "hike"  # идёт с рюкзачком
    FIND = "find"  # выкапывает монетку, у каждого вида по-своему
    CHEST = "chest"  # сидит с сундуком и ждёт, когда на него нажмут
    TREASURE = "treasure"  # сундук открылся
    REST = "rest"  # лежит, пока бодрствует другой питомец


# Ответы на прикосновения: доигрываются до конца, другие занятия их не обрывают.
REACTIONS = {State.SHAKE, State.DIZZY, State.PETTED, State.GRUMBLE}
# Занятия от скуки: их, наоборот, прерывает что угодно.
AMUSEMENTS = {State.TAIL, State.DIG, State.SNEEZE, State.BUTTERFLY, State.MUSIC, State.FIND}
ROOMY = {State.BUTTERFLY, State.FIND}  # нужно место впереди: пробежать или положить монетку
# Сцены игры с курсором. В GAZING рисунков два: смотрит прямо и смотрит вверх.
GAZING = {State.NOTICE, State.STALK, State.POISE, State.PROUD, State.WATCH, State.LOUNGE}
HUNT = GAZING | {State.CATCH, State.FLOP}
GAP = 0.65  # ближе к курсору сам не подходит, чтобы не попасть под щелчок; в размерах питомца
UP = 1.1  # курсор выше стольких размеров — смотрит вверх
FLIGHT = 0.85  # какую долю прыжка он в воздухе
CALM = {State.STAND, State.REST}  # можно позвать на что угодно
LEAVE_TIME = 40.0  # дольше до края экрана не идёт: просто пропадает


class Motion(Enum):
    GROUND = "ground"
    FALL = "fall"
    JUMP = "jump"
    DRAG = "drag"


@dataclass(frozen=True)
class PetConfig:
    walk_speed: float = 60.0  # пикселей в секунду
    gravity: float = 2200.0
    max_fall_speed: float = 1600.0
    jump_height: float = 700.0  # на сколько пикселей вверх может запрыгнуть
    jump_reach: float = 500.0
    edge_margin: float = 24.0  # не подходить к краю ближе
    step_height: float = 6.0
    stand_time: tuple = (4.0, 12.0)
    walk_time: tuple = (3.0, 9.0)
    yawn_time: float = 1.7
    happy_time: float = 2.1
    stretch_time: float = 2.8
    chase_speed: float = 200.0
    # Игра с курсором. Времена равны рисункам, расстояния — в размерах питомца.
    notice_time: float = 1.0
    stalk_speed: float = 95.0
    stalk_time: float = 4.5  # дольше не крадётся
    poise_time: float = 0.96
    catch_time: float = 0.8
    catch_from: float = 1.9  # с какого расстояния прыгает
    catch_height: float = 0.95  # 0 — не прыгает, а тянется лапой
    catch_luck: float = 0.6  # как часто ловит, если курсор не убежал
    again_chance: float = 0.25  # как часто после промаха пробует ещё раз
    patience: int = 0  # сколько раз ещё выждет перед броском, если курсор пока не достать
    lazy_chance: float = 0.05  # как часто вместо охоты ложится
    proud_time: float = 2.0
    flop_time: float = 2.4
    watch_time: float = 1.8
    lounge_time: float = 2.8
    lose_distance: float = 7.0  # курсор дальше этого — убежал
    hike_speed: float = 105.0
    run_in_time: float = 1.5  # вбегает на другой монитор с chase_speed
    shake_time: float = 0.88
    petted_time: float = 1.8  # столько ещё жмурится, когда гладить перестали
    grumble_time: float = 2.08
    dizzy_time: float = 2.6  # отсчёт идёт от конца тряски, даже пока его держат
    high_drop: float = 2.2  # с какой высоты летит, а не просто встаёт; в размерах лисёнка
    fly_gravity: float = 1300.0  # растопыренные лапы тормозят
    max_fly_speed: float = 620.0
    swing_speed: float = 600.0  # при такой скорости руки отклоняется сильнее всего
    swing_force: float = 90.0
    swing_damping: float = 3.0
    # Занятия от скуки длятся столько, сколько идут их рисунки в tools/make_sprites.py.
    tail_time: float = 2.86
    dig_time: float = 3.36
    sneeze_time: float = 2.24
    butterfly_time: float = 4.2
    butterfly_run: tuple = (0.7, 3.08)  # с какой по какую секунду бежит за бабочкой
    butterfly_speed: float = 60.0
    music_time: float = 5.76
    rest_time: tuple = (20.0, 60.0)
    find_time: float = 2.99
    chest_time: float = 45.0  # столько сидит с сундуком, потом принесёт его ещё раз
    treasure_time: float = 2.4
    turn_pause: float = 0.35  # на весу разворачивается не чаще, иначе при тряске мельтешит


@dataclass
class _Jump:
    start_x: float
    start_y: float
    target: object
    target_x: float
    height: float
    duration: float
    elapsed: float = 0.0


@dataclass(frozen=True)
class Prey:
    """Курсор, на который охотится питомец. size — рост питомца в пикселях."""

    x: float
    y: float
    size: float
    ceiling: float = -math.inf  # верх монитора: выше не прыгает


class Pet:
    """x — середина лап, y — линия, на которой они стоят, lift — высота прыжка за курсором."""

    def __init__(self, x, y, config=None, rng=None, naps=None):
        self.config = config or PetConfig()
        self.rng = rng or random.Random()
        self.naps = naps or Naps()
        self.x = float(x)
        self.y = float(y)
        self.facing = 1
        self.state = State.STAND
        self.motion = Motion.FALL
        self.forced_state = None
        self.platforms = []
        self.platform = None
        self._fall_speed = 0.0
        self._jump = None
        self._time_left = 0.0
        self._speed = self.config.walk_speed
        self.lift = 0.0
        self._prey = None  # курсор, пока идёт игра с ним
        self._gaze = 0  # 1 — курсор высоко
        self._leap = 0.0  # откуда прыгнул
        self._tries = 0  # сколько раз уже прыгал в этой игре
        self._exit = None  # уходит в поход: x, за которым его уже не видно, и сторона
        self._leaving = 0.0  # сколько секунд уходит
        self._inside = None  # возвращается: до какого x идёт
        self._high = None  # только что отпустили: выше скольких пикселей полетит
        self._dizzy = 0.0  # сколько секунд ещё кружится голова
        self._sleepy = False  # его разбудили, скоро досыпать
        self._swing = self._swing_speed = 0.0  # -1 — лапы отнесло влево, 1 — вправо
        self._hand_x = 0.0  # где была рука в прошлый раз
        self._since_turn = 0.0
        self._half = 0.0  # половина ширины рисунка, чтобы не копать за краем
        self._waits = 0  # сколько раз уже выждал
        self._paw = False  # дотянулся лапой до курсора
        self.found = False  # только что выкопал монетку
        self._plan = None  # занятие, ради которого он сначала отходит от края
        self._awake = 0.0  # сколько секунд не спал
        self._nap_luck = self.rng.random()
        # Когда питомцев двое (fox/core/pair.py).
        self.resting = False  # сейчас бодрствует другой: этот сидит, лежит и спит, но не ходит
        self.neighbour = None  # другой Pet, если он на экране
        self.space = 0.0  # ближе скольких пикселей к соседу не останавливается
        self.keep_off = ()  # точки (x, y), которые нельзя закрывать: курсор и место ввода
        self._errand = None  # идёт к соседу: (x, что там сделает)

    @property
    def busy(self):
        """Занят чем-то, кроме обычной прогулки: учится, спит, грустит, играет."""
        return bool(self.forced_state) or self.state not in (State.STAND, State.WALK)

    @property
    def moving(self):
        """Меняется ли положение само по себе — нужна ли плавная анимация."""
        if self.motion in (Motion.FALL, Motion.JUMP):
            return True
        if self.motion is Motion.DRAG:
            return bool(self._swing or self._swing_speed) or self.x != self._hand_x
        return self.motion is Motion.GROUND and self.state in (
            State.WALK, State.CATCH, State.BUTTERFLY, State.STALK, State.HIKE,
        )

    @property
    def hunting(self):
        """Играет с курсором."""
        return self.state in HUNT

    @property
    def leaving(self):
        """Собрался в поход, но ещё на экране."""
        return self._exit is not None

    @property
    def gone(self):
        """Ушёл за край экрана."""
        if self._exit is None:
            return False
        x, side = self._exit
        return (self.x - x) * side >= 0 or self._leaving > LEAVE_TIME

    @property
    def pose(self):
        """Наклон на весу от 0 до 4: 2 — висит прямо, больше — лапы вынесло вперёд."""
        if self.state in GAZING:
            return self._gaze
        if self.motion is not Motion.DRAG:
            return 2 if self.state in (State.HANG, State.HANG_DIZZY) else 0
        return 2 + round(max(-1.0, min(self._swing, 1.0)) * 2) * self.facing

    def set_platforms(self, platforms):
        """Новая картина окон. Питомец едет вместе с окном, на котором стоит."""
        self.platforms = list(platforms)
        if self.motion is Motion.JUMP:
            if self._jump.target not in self.platforms:
                self._start_fall()
            return
        if self.motion is not Motion.GROUND or self.platform in self.platforms:
            return
        if self._inside is not None:  # он ещё за краем экрана, под ним пола нет
            floors = [p for p in self.platforms if p.id == FLOOR_ID]
            if floors:
                self.platform = min(floors, key=self._floor_distance)
                self.y = float(self.platform.y)
            return
        old = self.platform
        # Полы мониторов друг над другом: остаёмся на своём.
        same = sorted(
            (p for p in self.platforms if p.id == old.id), key=lambda p: abs(p.y - self.y)
        )
        if old.id != FLOOR_ID:
            # Если сдвинулось само окно, левый край тянет питомца за собой.
            for platform in same:
                x = self.x + platform.left - old.left
                if platform.right - platform.left == old.right - old.left and platform.holds(x):
                    self.x, self.y, self.platform = x, float(platform.y), platform
                    return
        for platform in same:
            if platform.holds(self.x) and (old.id != FLOOR_ID or platform.y <= self.y):
                self.y, self.platform = float(platform.y), platform
                return
        self._start_fall()

    def force(self, state):
        """Закрепляет состояние (учёба, грусть). None возвращает обычное поведение."""
        self.forced_state = state
        if self.motion is Motion.GROUND and self.state not in REACTIONS | {State.HIKE}:
            self._enter(self._rest)

    @property
    def _rest(self):
        """К чему возвращается, когда закончил с остальным."""
        return State.HIKE if self._exit else self.forced_state or State.STAND

    def cheer(self):
        """Короткая радость, например от клика."""
        if self.motion is Motion.GROUND and self.state not in (
            State.SHAKE, State.DIZZY, State.HIKE, State.TREASURE,
        ):
            self._enter(State.HAPPY)

    def poke(self):
        """По нему щёлкнули. True, если этим его разбудили."""
        if self.state is State.GRUMBLE:
            return False
        if self.state is State.SLEEP and self.motion is Motion.GROUND:
            self._enter(State.GRUMBLE)
            return True
        self.cheer()
        return False

    def stroke(self):
        """Его гладят. Возвращает новое состояние или None, если ничего не изменилось."""
        if self.motion is not Motion.GROUND or self.state in (
            State.HIKE, State.CHEST, State.TREASURE,
        ):
            return None
        if self.state is State.PETTED:
            self._time_left = self.config.petted_time
            return None
        if self.state in REACTIONS:
            return None
        self._enter(State.GRUMBLE if self.state is State.SLEEP else State.PETTED)
        return self.state

    def shake(self):
        """Его трясут. True, если голова закружилась только что."""
        if self.motion is not Motion.DRAG:
            return False
        self._dizzy = self.config.dizzy_time
        if self.state is State.HANG_DIZZY:
            return False
        self._enter(State.HANG_DIZZY)
        return True

    def yawn(self):
        """Зевает и засыпает, если не занят."""
        free = not self.forced_state and self.state not in REACTIONS | {State.HIKE}
        if self.motion is Motion.GROUND and free:
            self._enter(State.YAWN)

    def stretch(self):
        """False, если сейчас не получится: падает, прыгает, его несут или только что трогали."""
        if self.motion is not Motion.GROUND or self.state in REACTIONS | {State.HIKE}:
            return False
        self._enter(State.STRETCH)
        return True

    def play(self, prey, may_leave_book=False):
        """Замечает курсор и начинает охоту. False, если занят."""
        reading = self.state is State.STUDY and self.forced_state is State.STUDY
        if self.motion is not Motion.GROUND or self._plan:
            return False
        if self.busy and not (reading and may_leave_book):
            return False
        self._prey, self._tries = prey, 0
        self._look_at(prey)
        self._enter(State.NOTICE)
        return True

    def aim(self, prey):
        """Где курсор сейчас. None — его не видно или он на другом мониторе."""
        self._prey = prey

    def touches(self, prey):
        """Курсор навели на самого питомца."""
        bottom = self.y - self.lift
        return abs(prey.x - self.x) <= prey.size / 2 and bottom - prey.size <= prey.y <= bottom

    def calm(self):
        """Перестаёт ловить курсор или бросает занятие от скуки. False, если был занят другим."""
        if not self.hunting and self.state not in AMUSEMENTS and not self._plan:
            return False
        self._enter(self._rest)
        return True

    def amuse(self, state, half):
        """Начинает занятие от скуки. half — половина ширины рисунка. False, если занят.

        Если здесь тесно, сначала отходит от края. От книги отрывается, а потом к ней вернётся.
        """
        reading = self.state is State.STUDY and self.forced_state is State.STUDY
        idle = self.state in CALM and not self.forced_state  # на бегу не начинает
        if self.motion is not Motion.GROUND or not (idle or reading):
            return False
        target = self._spot(state, half)
        if target is None:
            return False
        self._half = half
        if target != self.x:
            self._enter(State.WALK)
            self._time_left = math.inf
            self._plan = state
        else:
            self._begin(state)
        return True

    def offer_chest(self, may_leave_book=False):
        """Садится с сундуком. False, если занят."""
        reading = self.state is State.STUDY and self.forced_state is State.STUDY and may_leave_book
        idle = self.state in CALM | {State.WALK} and not self.forced_state
        if self.motion is not Motion.GROUND or self._plan or self._errand or not (idle or reading):
            return False
        self._enter(State.CHEST)
        return True

    def open_chest(self):
        """Сундук открыли. Если питомец сидел с ним, крышка откидывается, иначе он просто рад."""
        if self.state is State.CHEST:
            self._enter(State.TREASURE)
        else:
            self.cheer()

    def _begin(self, state):
        if state in ROOMY:  # бабочка улетает туда, где больше места
            self.facing = 1 if self._ahead(1) >= self._ahead(-1) else -1
        self._enter(state)

    def fits(self, state, half):
        """Найдётся ли на этой поверхности место для занятия."""
        return self._spot(state, half) is not None

    def _spot(self, state, half):
        """Ближайшее место для занятия: x или None, если поверхность слишком узкая."""
        if self.platform is None:
            return None
        if state is not State.DIG and state not in ROOMY:
            return self.x
        run = 2 * half if state in ROOMY else 0  # пробежать хотя бы свой рост
        left, right = self.platform.left + half, self.platform.right - half
        if right - left < run:
            return None
        spots = min(max(self.x, left), right - run), min(max(self.x, left + run), right)
        return min(spots, key=lambda x: abs(x - self.x))

    def room(self, half):
        """Сколько можно пробежать, чтобы рисунок не вышел за край. Меньше нуля — уже выходит."""
        if self.platform is None:
            return -1.0
        ahead = self._ahead(1) - half, self._ahead(-1) - half
        return max(ahead) if min(ahead) >= 0 else -1.0

    def run_in(self, platforms, x, y, facing):
        """Появляется на полу у края монитора и вбегает внутрь."""
        self.platforms = list(platforms)
        self.x, self.y = float(x), float(y)
        self.lift, self._inside, self._errand = 0.0, None, None
        self._dizzy, self._sleepy = 0.0, False
        floors = [p for p in self.platforms if p.id == FLOOR_ID]
        self._land(min(floors, key=self._floor_distance))
        self.facing = facing
        self._enter(State.WALK)
        self._time_left = self.config.run_in_time
        self._speed = self.config.chase_speed

    # --- когда питомцев двое ------------------------------------------------

    def set_resting(self, resting):
        """Его очередь отдыхать или бодрствовать. Начатое занятие доигрывает."""
        self.resting = resting
        if resting and self.free and self.state is State.WALK and not self.crowded:
            self._enter(State.STAND)

    @property
    def free(self):
        """Ничем не занят: просто стоит, лежит или гуляет."""
        idle = self.state in CALM | {State.WALK} and not self.forced_state
        return self.motion is Motion.GROUND and idle and not (self._plan or self._errand)

    @property
    def on_errand(self):
        return self._errand is not None

    @property
    def crowded(self):
        """Стоит там же, где сосед."""
        other = self.neighbour
        return (
            other is not None and abs(self.y - other.y) < self.space
            and abs(self.x - other.x) < self.space
        )

    def appear(self, x, y):
        """Оказывается в этом месте и встаёт на поверхность под ним."""
        self.x, self.y = float(x), float(y)
        self._exit = self._inside = None
        self._start_fall()

    @property
    def _yields(self):
        """Уступает место соседу. Отходит только один, иначе они так и шли бы рядом."""
        other = self.neighbour
        if not self.crowded or other.on_errand:  # тот только пробегает мимо
            return False
        if other.state not in CALM | {State.WALK} or other.forced_state:
            return True
        if self.resting != other.resting:
            return other.resting
        return id(self) < id(other)

    def go_to(self, x, then, speed=None):
        """Идёт по своей поверхности к x и там начинает then. False, если занят."""
        if not self.free:
            return False
        self._enter(State.WALK)
        self._time_left = math.inf
        margin = self._margin(self.platform)
        x = min(max(float(x), self.platform.left + margin), self.platform.right - margin)
        self._errand = x, then
        self._speed = speed or self.config.walk_speed
        return True

    def answer(self, state):
        """Отвечает соседу: поворачивается к нему и делает то же, что и он."""
        if not self.free:
            return False
        self._face_neighbour()
        self._enter(state)
        return True

    def _face_neighbour(self):
        if self.neighbour is not None and self.neighbour.x != self.x:
            self.facing = 1 if self.neighbour.x > self.x else -1

    def _run_errand(self, dt):
        x, then = self._errand
        step = self._speed * dt
        if abs(x - self.x) > step:
            self.facing = 1 if x > self.x else -1
            self.x += self.facing * step
            if self.platform.holds(self.x):
                return
            x = self.x = min(max(self.x, float(self.platform.left)), float(self.platform.right))
        self.x = float(x)
        self._face_neighbour()
        self._enter(then)

    def _make_room(self):
        """Отходит от соседа, а если за спиной край — мимо него на другую сторону."""
        apart = self.x - self.neighbour.x
        side = (-1 if self.resting else 1) if abs(apart) < 1 else (1 if apart > 0 else -1)
        if self._ahead(side) < self.space - abs(apart) + self._margin(self.platform):
            side = -side
        self._enter(State.WALK)
        self.facing = side
        self._time_left = 0.0  # остановится, как только место освободится

    def _covers(self, reach):
        """Точка, которую он закрывает или закроет через reach пикселей впереди."""
        for x, y in self.keep_off:
            if -self.space * 0.2 < self.y - y < self.space * 1.2:
                ahead = (x - self.x) * self.facing
                if -self.space * 0.6 < ahead < self.space * 0.6 + reach:
                    return x, y
        return None

    def _turns_back(self):
        """Впереди курсор, место ввода или сосед у самого края: дальше не идёт."""
        if (point := self._covers(self.space * 0.2)) and (point[0] - self.x) * self.facing > 0:
            return True
        other = self.neighbour
        if other is None or self.crowded or abs(self.y - other.y) >= self.space:
            return False
        near = 0 < (other.x - self.x) * self.facing < self.space * 1.1
        beyond = self._ahead(self.facing) - abs(other.x - self.x)
        return near and beyond < self.space + self._margin(self.platform)

    # --- поход ------------------------------------------------------------

    def leave(self, x, side):
        """Уходит за край экрана. x — где его уже не видно, side — 1 вправо, -1 влево."""
        self._exit, self._leaving = (x, side), 0.0
        if self.motion is Motion.GROUND:
            self._enter(State.HIKE)

    def stay(self):
        """Передумал уходить."""
        self._exit = None
        if self.state is State.HIKE:
            self._enter(self._rest)

    def come_in(self, platforms, x, y, side, inside):
        """Входит с похода из-за края: x — начало, side — куда идёт, inside — до какого места."""
        self._exit = None
        self.run_in(platforms, x, y, side)
        self.x, self._inside = float(x), float(inside)
        self._enter(State.HIKE)

    def _hike(self, dt):
        """Шаг с рюкзачком. С окна спускается на пол, а край экрана его не останавливает."""
        self._leaving += dt
        if self._inside is not None:
            self.x += self.facing * self.config.hike_speed * dt
            if (self.x - self._inside) * self.facing >= 0:
                self._inside = None
                self._enter(self.forced_state or State.HAPPY)
            return
        if self._exit is None:
            self._enter(self._rest)
            return
        self.facing = self._exit[1]
        self.x += self.facing * self.config.hike_speed * dt
        if self.platform.id != FLOOR_ID and not self.platform.holds(self.x):
            self._start_fall()

    def grab(self):
        self.lift, self._inside = 0.0, None
        self.motion = Motion.DRAG
        self.platform = None
        self._jump = None
        self._sleepy = self._sleepy or self.state in (State.SLEEP, State.GRUMBLE)
        self._swing = self._swing_speed = self._since_turn = 0.0
        self._hand_x = self.x
        self._enter(State.HANG_DIZZY if self._dizzy > 0 else State.HANG)

    def drag_to(self, x, y):
        if self.motion is Motion.DRAG:
            self.x, self.y = float(x), float(y)

    def release(self, size=96):
        """size — рост лисёнка в пикселях: от него зависит, высоко ли падать."""
        if self.motion is Motion.DRAG:
            self._start_fall()
            self._high = size * self.config.high_drop

    def update(self, dt):
        if self._dizzy > 0:
            self._dizzy = max(self._dizzy - dt, 0.0)
        if self.motion is Motion.DRAG:
            self._hang(dt)
        elif self.motion is Motion.FALL:
            self._fall(dt)
        elif self.motion is Motion.JUMP:
            self._fly(dt)
        elif self.motion is Motion.GROUND:
            self._live(dt)

    # --- в руке ---------------------------------------------------------

    def _hang(self, dt):
        """Качается, как маятник: отстаёт от руки, а когда она замирает, пролетает вперёд."""
        if self.state is State.HANG_DIZZY and not self._dizzy:
            self._enter(State.HANG)
        if dt <= 0:
            return
        config = self.config
        speed = (self.x - self._hand_x) / dt
        self._hand_x = self.x
        self._since_turn += dt
        if speed * self.facing < -60 and self._since_turn >= config.turn_pause:
            self.facing = -self.facing
            self._since_turn = 0.0
        target = max(-1.0, min(-speed / config.swing_speed, 1.0))
        steps = min(math.ceil(dt / 0.02), 50)
        for _ in range(steps):
            force = config.swing_force * (target - self._swing)
            self._swing_speed += (force - config.swing_damping * self._swing_speed) * dt / steps
            self._swing += self._swing_speed * dt / steps
        if not target and abs(self._swing) < 0.05 and abs(self._swing_speed) < 0.3 or dt > 1:
            self._swing = self._swing_speed = 0.0

    # --- движение -------------------------------------------------------

    def _start_fall(self):
        self.y -= self.lift  # сорвался посреди прыжка за курсором
        self.lift = 0.0
        self._prey = None
        self.motion = Motion.FALL
        self.platform = None
        self._jump = None
        self._fall_speed = 0.0
        self._high = None
        self.state = State.STAND
        self._plan = self._errand = None

    def _land(self, platform):
        self.motion = Motion.GROUND
        self.platform = platform
        self.x = min(max(self.x, float(platform.left)), float(platform.right))
        self.y = float(platform.y)
        self._jump = None
        self._recover(State.SHAKE if self.state is State.FLY else None)

    def _recover(self, state=None):
        """Приходит в себя после прикосновения: голова, шерсть, досыпание — по очереди."""
        if self._dizzy > 0:
            self._enter(State.DIZZY)
            self._time_left, self._dizzy = self._dizzy, 0.0
        elif state:
            self._enter(state)
        elif self._rest is not State.STAND:
            self._enter(self._rest)
        else:
            self._enter(State.GRUMBLE if self._sleepy else State.STAND)

    def _fall(self, dt):
        if not self.platforms:
            return
        below = [p for p in self.platforms if p.holds(self.x) and self.y <= p.y]
        if self._high is not None:
            if below and min(p.y for p in below) - self.y > self._high:
                self.state = State.FLY
            self._high = None
        config, flying = self.config, self.state is State.FLY
        speed = min(
            self._fall_speed + (config.fly_gravity if flying else config.gravity) * dt,
            config.max_fly_speed if flying else config.max_fall_speed,
        )
        self._fall_speed = speed
        new_y = self.y + speed * dt
        if not below:
            # Мимо всех поверхностей (за краем экрана или под полом) — на ближайший пол.
            self._land(min(self.platforms, key=self._floor_distance))
            return
        nearest = min(below, key=lambda p: p.y)
        if new_y >= nearest.y:
            self._land(nearest)
        else:
            self.y = new_y

    def _floor_distance(self, platform):
        if platform.id != FLOOR_ID:
            return math.inf
        dx = max(platform.left - self.x, 0, self.x - platform.right)
        return dx + abs(platform.y - self.y)

    def _start_jump(self, platform):
        margin = self._margin(platform)
        target_x = min(max(self.x, platform.left + margin), platform.right - margin)
        rise = max(self.y - platform.y, 0.0)
        height = rise + 40.0
        if abs(target_x - self.x) >= 1:
            self.facing = 1 if target_x > self.x else -1
        self.motion = Motion.JUMP
        self.state = State.WALK
        self.platform = None
        self._jump = _Jump(
            self.x, self.y, platform, target_x, height, 0.45 + height / 1200.0
        )

    def _fly(self, dt):
        jump = self._jump
        jump.elapsed += dt
        t = min(jump.elapsed / jump.duration, 1.0)
        # Парабола через старт, вершину высотой height и точку приземления.
        rise = jump.start_y - jump.target.y
        root_up, root_down = math.sqrt(jump.height), math.sqrt(jump.height - rise)
        phase = -root_up + (root_up + root_down) * t
        self.x = jump.start_x + (jump.target_x - jump.start_x) * t
        self.y = jump.start_y - jump.height + phase * phase
        if t >= 1.0:
            self._land(jump.target)

    def _ahead(self, facing):
        return self.platform.right - self.x if facing > 0 else self.x - self.platform.left

    def _margin(self, platform):
        return min(self.config.edge_margin, (platform.right - platform.left) / 2)

    # --- поведение на поверхности ---------------------------------------

    def _enter(self, state):
        if self.lift and self.motion is Motion.GROUND:  # прыжок оборвали в воздухе
            self._start_fall()
            return
        config = self.config
        if state not in HUNT:
            self._prey = None
        self.state = state
        self._plan = self._errand = None
        self._speed = config.walk_speed
        if state not in REACTIONS and state not in (State.HANG, State.HANG_DIZZY):
            self._sleepy = False
        if state is State.STAND:
            self._time_left = self.rng.uniform(*config.stand_time)
        elif state is State.WALK:
            self._time_left = self.rng.uniform(*config.walk_time)
        elif state is State.REST:
            self._time_left = self.rng.uniform(*config.rest_time)
        elif state is State.SLEEP:
            self._time_left = self.naps.length(self.rng.random())
            self._awake, self._nap_luck = 0.0, self.rng.random()
        elif state is State.YAWN:
            self._time_left = config.yawn_time
        elif state is State.HAPPY:
            self._time_left = config.happy_time
        elif state is State.STRETCH:
            self._time_left = config.stretch_time
        elif state is State.CATCH:
            self._time_left = config.catch_time
            self._leap = self.x
            self._paw = False
            self._waits = 0
            self._tries += 1
        elif state is State.SHAKE:
            self._time_left = config.shake_time
        elif state is State.PETTED:
            self._time_left = config.petted_time
        elif state is State.GRUMBLE:
            self._time_left = config.grumble_time
        elif state in AMUSEMENTS | HUNT | {State.CHEST, State.TREASURE}:
            self._time_left = getattr(config, f"{state.value}_time")
        else:
            self._time_left = math.inf

    def _live(self, dt):
        if self._plan:
            self._approach(dt)
            return
        if self._errand:
            self._run_errand(dt)
            return
        if self.state in CALM and not self.forced_state and self._yields:
            self._make_room()
        if self.state is not State.SLEEP and not self.forced_state:
            self._awake += dt
        if self.state is State.WALK and not self._walk(dt):
            return
        if self.state is State.HIKE:
            self._hike(dt)
            return
        if self.hunting:
            if self._hunt(dt):
                return
        elif self.state is State.BUTTERFLY:
            self._flutter(dt)
        # Окно под ним могли сделать уже.
        if (self.state is State.DIG or self.state in ROOMY) and self.room(self._half) < 0:
            self.calm()
            return
        self._time_left -= dt
        passing = self.state is State.WALK and (self._yields or self._covers(0) is not None)
        if self._time_left <= 0 and not passing:
            self._choose_next()

    def _choose_next(self):
        previous = self.state
        self.found = previous is State.FIND
        if previous is State.DIZZY:
            self._enter(State.SHAKE)
        elif previous is State.SHAKE:
            self._recover()
        elif self.hunting:
            self._enter(self._after_hunt(previous))
        elif self._rest is not State.STAND:
            self._enter(self._rest)
        elif previous in (State.YAWN, State.GRUMBLE):
            self._enter(State.SLEEP)
        elif previous is not State.STAND:
            self._enter(State.STAND)
        else:
            if self.naps.due(self._awake, self._nap_luck):
                self._enter(State.YAWN)
            elif self.resting:
                self._enter(State.REST)
            elif self.rng.random() < 0.28 and self._try_jump():
                return
            else:
                if self.rng.random() < 0.5:
                    self.facing = -self.facing
                self._enter(State.WALK)

    def _try_jump(self):
        config = self.config
        targets = []
        for platform in self.platforms:
            if platform == self.platform:
                continue
            rise = self.y - platform.y
            distance = max(platform.left - self.x, 0, self.x - platform.right)
            if 0 <= rise <= config.jump_height and distance <= config.jump_reach:
                targets.append(platform)
        if not targets:
            return False
        self._start_jump(self.rng.choice(targets))
        return True

    def _approach(self, dt):
        """Идёт туда, где хватит места для задуманного занятия, и начинает его."""
        target = self._spot(self._plan, self._half)
        if target is None:  # окно под ним успели сузить
            self.calm()
            return
        step = self._speed * dt
        if abs(target - self.x) > step:
            self.facing = 1 if target > self.x else -1
            self.x += self.facing * step
        else:
            self.x = float(target)
            self._begin(self._plan)

    def _look_at(self, prey):
        across = prey.x - self.x
        if abs(across) > 0.15 * prey.size:  # над самой головой не мельтешит
            self.facing = 1 if across > 0 else -1
        self._gaze = int(self.y - prey.y > UP * prey.size)

    def _hunt(self, dt):
        """Шаг игры с курсором. True — сцена уже сменилась."""
        prey, state = self._prey, self.state
        if state is State.CATCH:
            self._spring(dt)
            return False
        if prey is not None and state is not State.FLOP:
            self._look_at(prey)
        if state in (State.NOTICE, State.STALK, State.POISE) and self._lost(prey):
            self._enter(State.WATCH)
            return True
        if state is State.STALK and self._creep(dt):
            self._enter(State.POISE)
            return True
        return False

    def _lost(self, prey):
        if prey is None:
            return True
        far = self.config.lose_distance * prey.size
        return abs(prey.x - self.x) > far or not -prey.size < self.y - prey.y < far

    def _creep(self, dt):
        """Крадётся к курсору, но не уходит с поверхности. True — дальше только прыгать."""
        prey = self._prey
        left = abs(prey.x - self.x) - self.config.catch_from * prey.size
        room = self._ahead(self.facing) - self._margin(self.platform)
        step = min(self.config.stalk_speed * dt, left, room)
        if step > 0:
            self.x += self.facing * step
        return min(left, room) <= self.config.stalk_speed * dt

    def _spring(self, dt):
        """Прыжок по дуге рядом с курсором: окно питомца под курсор не попадает."""
        prey, config = self._prey, self.config
        if prey is None:
            return
        if not config.catch_height:
            self._paw = self._paw or self._reached(prey)
            return
        done = min((1 - (self._time_left - dt) / config.catch_time) / FLIGHT, 1.0)
        side, gap = self.facing, GAP * prey.size
        margin = self._margin(self.platform)
        limit = prey.x - side * gap
        target = min(max(limit, self.platform.left + margin), self.platform.right - margin)
        if (target - self._leap) * side < 0:  # ближе уже некуда
            target = self._leap
        x = self._leap + (target - self._leap) * done
        high = 4 * done * (1 - done) * config.catch_height * prey.size
        high = min(high, self.y - prey.size - prey.ceiling)
        if abs(prey.x - x) < gap:  # курсор придвинули к нему самому
            if prey.y < self.y - prey.size:  # он над головой: не задеть его в прыжке
                high = min(high, self.y - prey.size - prey.y - 0.15 * prey.size)
            elif self.lift:  # он под лапами: приземлиться рядом
                x = min(max(limit, self.platform.left), self.platform.right)
        self.x, self.lift = float(x), max(float(high), 0.0) if done < 1 else 0.0

    def _after_hunt(self, previous):
        """Что дальше, когда сцена закончилась сама."""
        config, prey, luck = self.config, self._prey, self.rng.random()
        if previous is State.NOTICE:
            if luck < config.lazy_chance:
                return State.LOUNGE
            near = abs(prey.x - self.x) <= config.catch_from * prey.size
            return State.POISE if near else State.STALK
        if previous is State.STALK:  # не догнал; тот, кто не прыгает, и пробовать не станет
            return State.POISE if config.catch_height else State.LOUNGE
        if previous is State.POISE:
            if self._waits < config.patience and not self._reached(prey):
                self._waits += 1
                near = abs(prey.x - self.x) <= config.catch_from * prey.size
                return State.POISE if near else State.STALK
            return State.CATCH
        if previous is State.CATCH:
            caught = self._paw or self._reached(prey)
            return State.PROUD if caught and luck < config.catch_luck else State.FLOP
        if previous is State.FLOP and not self._lost(prey):
            if self._tries < 3 and luck < config.again_chance:
                return State.NOTICE
        return self._rest

    def _reached(self, prey):
        if prey is None:
            return False
        near = abs(prey.x - self.x) <= (GAP + 0.45) * prey.size
        up = (self.y - prey.y) / prey.size
        return near and -0.5 <= up <= 1.4 + self.config.catch_height

    def _flutter(self, dt):
        """Бежит за бабочкой, но останавливается там, где рисунок дошёл бы до края."""
        start, end = self.config.butterfly_run
        if start <= self.config.butterfly_time - self._time_left < end:
            step = self.config.butterfly_speed * dt
            self.x += self.facing * max(min(step, self._ahead(self.facing) - self._half), 0.0)

    def _walk(self, dt):
        """Шаг по поверхности. False — если питомец с неё спрыгнул."""
        platform = self.platform
        margin = self._margin(platform)
        if self.space and self._turns_back():
            self.facing = -self.facing
            if self._turns_back():  # с обеих сторон занято
                return True
        self.x += self.facing * self._speed * dt
        left, right = platform.left + margin, platform.right - margin
        if (self.facing > 0 and self.x < right) or (self.facing < 0 and self.x > left):
            return True
        edge = platform.right if self.facing > 0 else platform.left
        beyond = edge + self.facing * (margin + 1)
        if self.rng.random() < 0.5:  # с пола — только на соседний монитор, который ниже
            below = [p for p in self.platforms if p.holds(beyond) and p.y > self.y]
            if below:
                self.x = float(beyond)
                self._start_fall()
                return False
        self.x = float(right if self.facing > 0 else left)
        self.facing = -self.facing
        return True

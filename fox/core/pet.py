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
    CATCH = "catch"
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


# Ответы на прикосновения: доигрываются до конца, другие занятия их не обрывают.
REACTIONS = {State.SHAKE, State.DIZZY, State.PETTED, State.GRUMBLE}
# Занятия от скуки: их, наоборот, прерывает что угодно.
AMUSEMENTS = {State.TAIL, State.DIG, State.SNEEZE, State.BUTTERFLY, State.MUSIC}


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
    catch_time: float = 3.0
    chase_speed: float = 200.0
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


class Pet:
    """x — середина лап, y — линия, на которой они стоят."""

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
        self._aim = None  # за чем бежит: x и расстояние, ближе которого не подходит
        self._high = None  # только что отпустили: выше скольких пикселей полетит
        self._dizzy = 0.0  # сколько секунд ещё кружится голова
        self._sleepy = False  # его разбудили, скоро досыпать
        self._swing = self._swing_speed = 0.0  # -1 — лапы отнесло влево, 1 — вправо
        self._hand_x = 0.0  # где была рука в прошлый раз
        self._since_turn = 0.0
        self._half = 0.0  # половина ширины рисунка, чтобы не копать за краем
        self._plan = None  # занятие, ради которого он сначала отходит от края
        self._awake = 0.0  # сколько секунд не спал
        self._nap_luck = self.rng.random()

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
            State.WALK, State.CATCH, State.BUTTERFLY,
        )

    @property
    def pose(self):
        """Наклон на весу от 0 до 4: 2 — висит прямо, больше — лапы вынесло вперёд."""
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
        if self.motion is Motion.GROUND and self.state not in REACTIONS:
            self._enter(state or State.STAND)

    def cheer(self):
        """Короткая радость, например от клика."""
        if self.motion is Motion.GROUND and self.state not in (State.SHAKE, State.DIZZY):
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
        if self.motion is not Motion.GROUND:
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
        free = not self.forced_state and self.state not in REACTIONS
        if self.motion is Motion.GROUND and free:
            self._enter(State.YAWN)

    def stretch(self):
        """False, если сейчас не получится: падает, прыгает, его несут или только что трогали."""
        if self.motion is not Motion.GROUND or self.state in REACTIONS:
            return False
        self._enter(State.STRETCH)
        return True

    def play(self, x, gap):
        """Начинает ловить курсор. False, если занят."""
        if self.motion is not Motion.GROUND or self.busy:
            return False
        self._enter(State.CATCH)
        self.aim(x, gap)
        return True

    def calm(self):
        """Перестаёт ловить курсор или бросает занятие от скуки. False, если был занят другим."""
        if self.state is not State.CATCH and self.state not in AMUSEMENTS and not self._plan:
            return False
        self._enter(self.forced_state or State.STAND)
        return True

    def amuse(self, state, half):
        """Начинает занятие от скуки. half — половина ширины рисунка. False, если занят.

        Если здесь тесно, сначала отходит от края. От книги отрывается, а потом к ней вернётся.
        """
        reading = self.state is State.STUDY and self.forced_state is State.STUDY
        idle = self.state is State.STAND and not self.forced_state  # на бегу не начинает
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

    def _begin(self, state):
        if state is State.BUTTERFLY:  # бабочка улетает туда, где больше места
            self.facing = 1 if self._ahead(1) >= self._ahead(-1) else -1
        self._enter(state)

    def fits(self, state, half):
        """Найдётся ли на этой поверхности место для занятия."""
        return self._spot(state, half) is not None

    def _spot(self, state, half):
        """Ближайшее место для занятия: x или None, если поверхность слишком узкая."""
        if self.platform is None:
            return None
        if state not in (State.DIG, State.BUTTERFLY):
            return self.x
        run = 2 * half if state is State.BUTTERFLY else 0  # пробежать хотя бы свой рост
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
        self._dizzy, self._sleepy = 0.0, False
        floors = [p for p in self.platforms if p.id == FLOOR_ID]
        self._land(min(floors, key=self._floor_distance))
        self.facing = facing
        self._enter(State.WALK)
        self._time_left = self.config.run_in_time
        self._speed = self.config.chase_speed

    def aim(self, x, gap):
        self._aim = x, gap

    def grab(self):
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
        self.motion = Motion.FALL
        self.platform = None
        self._jump = None
        self._fall_speed = 0.0
        self._high = None
        self.state = State.STAND
        self._plan = None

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
        elif self.forced_state:
            self._enter(self.forced_state)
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
        config = self.config
        self.state = state
        self._plan = None
        self._speed = config.walk_speed
        if state not in REACTIONS and state not in (State.HANG, State.HANG_DIZZY):
            self._sleepy = False
        if state is State.STAND:
            self._time_left = self.rng.uniform(*config.stand_time)
        elif state is State.WALK:
            self._time_left = self.rng.uniform(*config.walk_time)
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
            self._aim = None
        elif state is State.SHAKE:
            self._time_left = config.shake_time
        elif state is State.PETTED:
            self._time_left = config.petted_time
        elif state is State.GRUMBLE:
            self._time_left = config.grumble_time
        elif state in AMUSEMENTS:
            self._time_left = getattr(config, f"{state.value}_time")
        else:
            self._time_left = math.inf

    def _live(self, dt):
        if self._plan:
            self._approach(dt)
            return
        if self.state is not State.SLEEP and not self.forced_state:
            self._awake += dt
        if self.state is State.WALK and not self._walk(dt):
            return
        if self.state is State.CATCH:
            self._chase(dt)
        elif self.state is State.BUTTERFLY:
            self._flutter(dt)
        # Окно под ним могли сделать уже.
        if self.state in (State.DIG, State.BUTTERFLY) and self.room(self._half) < 0:
            self.calm()
            return
        self._time_left -= dt
        if self._time_left <= 0:
            self._choose_next()

    def _choose_next(self):
        previous = self.state
        if previous is State.DIZZY:
            self._enter(State.SHAKE)
        elif previous is State.SHAKE:
            self._recover()
        elif self.forced_state:
            self._enter(self.forced_state)
        elif previous in (State.YAWN, State.GRUMBLE):
            self._enter(State.SLEEP)
        elif previous is not State.STAND:
            self._enter(State.STAND)
        else:
            if self.naps.due(self._awake, self._nap_luck):
                self._enter(State.YAWN)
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

    def _chase(self, dt):
        """Бежит к курсору, но не уходит с поверхности."""
        if self._aim is None:
            return
        x, gap = self._aim
        distance = x - self.x
        if abs(distance) >= 1:
            self.facing = 1 if distance > 0 else -1
        step = min(max(abs(distance) - gap, 0.0), self.config.chase_speed * dt)
        margin = self._margin(self.platform)
        left, right = self.platform.left + margin, self.platform.right - margin
        target = min(max(self.x + self.facing * step, left), right)
        if (target - self.x) * self.facing > 0:  # у самого края назад не отскакивает
            self.x = float(target)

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

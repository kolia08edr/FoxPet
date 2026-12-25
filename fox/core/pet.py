"""Поведение питомца: что он делает и где находится. Без Qt и Windows."""

import math
import random
from dataclasses import dataclass
from enum import Enum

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
    sleep_time: tuple = (60.0, 180.0)
    yawn_time: float = 1.7
    happy_time: float = 2.1
    stretch_time: float = 2.8
    catch_time: float = 3.0
    chase_speed: float = 200.0
    run_in_time: float = 1.5  # вбегает на другой монитор с chase_speed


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

    def __init__(self, x, y, config=None, rng=None):
        self.config = config or PetConfig()
        self.rng = rng or random.Random()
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

    @property
    def moving(self):
        """Меняется ли положение само по себе — нужна ли плавная анимация."""
        if self.motion in (Motion.FALL, Motion.JUMP):
            return True
        return self.motion is Motion.GROUND and self.state in (State.WALK, State.CATCH)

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
        if self.motion is Motion.GROUND:
            self._enter(state or State.STAND)

    def cheer(self):
        """Короткая радость, например от клика."""
        if self.motion is Motion.GROUND:
            self._enter(State.HAPPY)

    def yawn(self):
        """Зевает и засыпает, если не занят."""
        if self.motion is Motion.GROUND and not self.forced_state:
            self._enter(State.YAWN)

    def stretch(self):
        """False, если сейчас не получится: падает, прыгает или его несут."""
        if self.motion is not Motion.GROUND:
            return False
        self._enter(State.STRETCH)
        return True

    def play(self, x, gap):
        """Начинает ловить курсор. False, если занят."""
        idle = self.state in (State.STAND, State.WALK) and not self.forced_state
        if self.motion is not Motion.GROUND or not idle:
            return False
        self._enter(State.CATCH)
        self.aim(x, gap)
        return True

    def calm(self):
        """Перестаёт ловить курсор."""
        if self.state is State.CATCH:
            self._enter(State.STAND)

    def run_in(self, platforms, x, y, facing):
        """Появляется на полу у края монитора и вбегает внутрь."""
        self.platforms = list(platforms)
        self.x, self.y = float(x), float(y)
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
        self._enter(State.STAND)

    def drag_to(self, x, y):
        if self.motion is Motion.DRAG:
            if abs(x - self.x) >= 1:
                self.facing = 1 if x > self.x else -1
            self.x, self.y = float(x), float(y)

    def release(self):
        if self.motion is Motion.DRAG:
            self._start_fall()

    def update(self, dt):
        if self.motion is Motion.FALL:
            self._fall(dt)
        elif self.motion is Motion.JUMP:
            self._fly(dt)
        elif self.motion is Motion.GROUND:
            self._live(dt)

    # --- движение -------------------------------------------------------

    def _start_fall(self):
        self.motion = Motion.FALL
        self.platform = None
        self._jump = None
        self._fall_speed = 0.0
        self.state = State.STAND

    def _land(self, platform):
        self.motion = Motion.GROUND
        self.platform = platform
        self.x = min(max(self.x, float(platform.left)), float(platform.right))
        self.y = float(platform.y)
        self._jump = None
        self._enter(self.forced_state or State.STAND)

    def _fall(self, dt):
        if not self.platforms:
            return
        speed = min(self._fall_speed + self.config.gravity * dt, self.config.max_fall_speed)
        self._fall_speed = speed
        new_y = self.y + speed * dt
        below = [p for p in self.platforms if p.holds(self.x) and self.y <= p.y]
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

    def _margin(self, platform):
        return min(self.config.edge_margin, (platform.right - platform.left) / 2)

    # --- поведение на поверхности ---------------------------------------

    def _enter(self, state):
        config = self.config
        self.state = state
        self._speed = config.walk_speed
        if state is State.STAND:
            self._time_left = self.rng.uniform(*config.stand_time)
        elif state is State.WALK:
            self._time_left = self.rng.uniform(*config.walk_time)
        elif state is State.SLEEP:
            self._time_left = self.rng.uniform(*config.sleep_time)
        elif state is State.YAWN:
            self._time_left = config.yawn_time
        elif state is State.HAPPY:
            self._time_left = config.happy_time
        elif state is State.STRETCH:
            self._time_left = config.stretch_time
        elif state is State.CATCH:
            self._time_left = config.catch_time
            self._aim = None
        else:
            self._time_left = math.inf

    def _live(self, dt):
        if self.state is State.WALK and not self._walk(dt):
            return
        if self.state is State.CATCH:
            self._chase(dt)
        self._time_left -= dt
        if self._time_left <= 0:
            self._choose_next()

    def _choose_next(self):
        previous = self.state
        if self.forced_state:
            self._enter(self.forced_state)
        elif previous is State.YAWN:
            self._enter(State.SLEEP)
        elif previous is not State.STAND:
            self._enter(State.STAND)
        else:
            roll = self.rng.random()
            if roll < 0.12:
                self._enter(State.YAWN)
            elif roll < 0.37 and self._try_jump():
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

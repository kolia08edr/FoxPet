"""Где лисёнку место, когда какой-то монитор занят полноэкранной игрой или видео."""

from dataclasses import dataclass, replace
from enum import Enum

from fox.core.surfaces import Rect, fullscreen_monitors

MOVE_DELAY = 1.0  # столько секунд полный экран должен продержаться, чтобы лисёнок перебежал
FREE_DELAY = 3.0  # столько не заходит на освободившийся монитор: вдруг это Alt+Tab
BLINK = 1.0  # перерыв короче этого не начинает отсчёт MOVE_DELAY заново


class Action(Enum):
    STAY = "stay"  # его монитор свободен
    WAIT = "wait"  # монитор только что заняли: спрятаться и подождать
    MOVE = "move"  # перебраться на свободный монитор
    HIDE = "hide"  # свободных мониторов нет


@dataclass(frozen=True)
class Entry:
    """Откуда вбегать: x — середина лап, y — пол."""

    x: float
    y: float
    facing: int


@dataclass(frozen=True)
class Door:
    """Край экрана, за который уходят в поход и из-за которого возвращаются."""

    bounds: Rect  # монитор: за его границами питомца не рисуют
    side: int  # 1 — правый край, -1 — левый
    outside: float  # x, где питомца уже не видно
    inside: float  # x, где он уже вошёл
    y: float  # пол


@dataclass(frozen=True)
class View:
    monitors: tuple = ()
    windows: tuple = ()
    busy: tuple = ()  # заняты полным экраном прямо сейчас
    allowed: tuple = ()  # где лисёнку можно ходить
    home: object = None  # монитор, на котором он стоит
    action: Action = Action.STAY

    def places(self, size):
        """Свободные мониторы без полосы у занятых, чтобы лисёнок не выглядывал поверх игры.

        size — его размер в логических пикселях.
        """
        closed = [m for m in self.monitors if m not in self.allowed]
        return [_trim(monitor, closed, size * monitor.scale / 2) for monitor in self.allowed]

    def headroom(self, size):
        return round(size * max((m.scale for m in self.allowed), default=1.0))

    def entry(self, x, size):
        """Край ближайшего к занятому свободного монитора."""
        home, place = self.home.bounds, self._nearest(size)
        half = size * place.scale / 2
        left = max(place.work.left, place.bounds.left + half)
        right = min(place.work.right, place.bounds.right - half)
        if home.right <= place.bounds.left:
            from_left = True
        elif home.left >= place.bounds.right:
            from_left = False
        else:  # один над другим
            from_left = x - left <= right - x
        return Entry(left if from_left else right, place.work.bottom, 1 if from_left else -1)

    def door(self, x, size):
        """Ближайший к x край своего монитора, а если он занят — свободного рядом.

        Лучше тот край, за которым нет другого монитора. Рядом с занятым питомец
        границу не переходит. None, если свободных мониторов нет.
        """
        if self.home is None or not self.allowed:
            return None
        place = self._nearest(size)
        bounds, half = place.bounds, size * place.scale / 2
        choices = []
        for side, edge in ((-1, bounds.left), (1, bounds.right)):
            beside = [
                m for m in self.monitors
                if m.bounds.top < bounds.bottom and m.bounds.bottom > bounds.top
                and abs((m.bounds.right if side < 0 else m.bounds.left) - edge) < 2 * half
            ]
            closed = any(m not in self.allowed for m in beside)
            choices.append((closed, bool(beside), abs(x - edge), side, edge))
        closed, _, _, side, edge = min(choices)
        outside = edge + side * half * (-1 if closed else 1)
        return Door(bounds, side, outside, edge - side * 4 * half, place.work.bottom)

    def _nearest(self, size):
        """Свой монитор, а если он занят — ближайший свободный."""
        home = self.home.bounds
        return min(
            self.places(size),
            key=lambda m: (_distance(m.bounds, home), abs(_middle(m.bounds) - _middle(home))),
        )


class ScreenWatch:
    """Помнит, какие мониторы заняты и давно ли. now — секунды монотонных часов."""

    def __init__(self):
        self._since = {}  # когда монитор заняли
        self._last = {}  # когда его в последний раз видели занятым
        self._closed_until = {}

    def update(self, monitors, windows, x, y, now):
        monitors, windows = tuple(monitors), tuple(windows)
        if not monitors:
            return View()
        busy = tuple(fullscreen_monitors(monitors, windows))
        for monitor in busy:
            key = monitor.key
            since = self._since.setdefault(key, now)
            self._last[key] = now
            if now - since >= MOVE_DELAY:
                self._closed_until[key] = now + FREE_DELAY
        busy_keys = {m.key for m in busy}
        for key in [k for k in self._since if k not in busy_keys]:
            if now - self._last[key] >= BLINK:
                del self._since[key], self._last[key]
        self._closed_until = {k: t for k, t in self._closed_until.items() if t > now}

        home = min(monitors, key=lambda m: _distance_to(m.bounds, x, y - 1))  # y — уже под лапами
        free = tuple(m for m in monitors if m not in busy)
        # Оттуда, где он уже стоит, выгонять незачем.
        allowed = tuple(m for m in free if m.key not in self._closed_until or m == home) or free
        if home not in busy:
            action = Action.STAY
        elif not allowed:
            action = Action.HIDE
        elif now - self._since[home.key] < MOVE_DELAY:
            action = Action.WAIT
        else:
            action = Action.MOVE
        return View(monitors, windows, busy, allowed, home, action)


def _middle(rect):
    return (rect.left + rect.right) / 2


def _distance(one, other):
    dx = max(one.left - other.right, other.left - one.right, 0)
    dy = max(one.top - other.bottom, other.top - one.bottom, 0)
    return dx * dx + dy * dy


def _distance_to(rect, x, y):
    # Правая и нижняя границы принадлежат уже соседнему монитору.
    dx = max(rect.left - x, x - rect.right + 1, 0)
    dy = max(rect.top - y, y - rect.bottom + 1, 0)
    return dx * dx + dy * dy


def _trim(monitor, closed, gap):
    bounds, work = monitor.bounds, monitor.work
    left, top, right = work.left, work.top, work.right
    for other in (m.bounds for m in closed):
        if other.top < bounds.bottom and other.bottom > bounds.top:
            if 0 <= bounds.left - other.right < gap:
                left = max(left, round(bounds.left + gap))
            if 0 <= other.left - bounds.right < gap:
                right = min(right, round(bounds.right - gap))
        if other.left < bounds.right and other.right > bounds.left:
            if 0 <= bounds.top - other.bottom < gap:
                top = max(top, round(bounds.top + gap))  # запас на прыжок
    return replace(monitor, work=Rect(left, top, right, work.bottom))

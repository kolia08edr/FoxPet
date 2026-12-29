"""Игра с курсором: когда питомцу пора поохотиться. Сама сцена — в fox/core/pet.py."""

import random
from dataclasses import dataclass

from fox.core.pet import GAP


@dataclass(frozen=True)
class CursorRule:
    distance: float  # как близко должен быть курсор, в размерах питомца
    height: float  # и насколько выше лап
    chance: float
    pause_minutes: dict  # {from, to} — пауза между играми
    study_pause_minutes: dict  # то же, пока питомец сидит с книгой

    def __post_init__(self):
        if self.chance > 1:
            raise ValueError("в разделе cursor chance должно быть от 0 до 1")
        for name in ("pause_minutes", "study_pause_minutes"):
            value = getattr(self, name)
            if not isinstance(value, dict) or set(value) != {"from", "to"}:
                raise ValueError(f"в разделе cursor {name} должно содержать from и to")
            if value["from"] > value["to"]:
                raise ValueError(f"в разделе cursor {name}: from не должно быть больше to")


class CursorPlay:
    """Решает, пора ли охотиться: курсор движется рядом, и питомец давно с ним не играл.

    Помнит только прошлое положение курсора, чтобы понять, что он движется.
    """

    def __init__(self, rule, rng=None, playful=1.0):
        """playful — во сколько раз этот вид играет чаще обычного."""
        self._rule = rule
        self._rng = rng or random.Random()
        self.playful = playful
        self._cursor = None
        self._next = self._next_break = 0.0
        self._reading = False

    def wants(self, seconds, cursor, pet, size, reading=False):
        """seconds — любые часы, идущие вперёд; pet — середина лап; size — рост питомца.

        cursor — None, если его не видно. reading — питомец сидит с книгой.
        """
        moved = None not in (self._cursor, cursor) and cursor != self._cursor
        self._cursor = cursor
        if reading and not self._reading:  # только сел за книгу
            soon = seconds + self._rule.study_pause_minutes["from"] * 60
            self._next_break = max(self._next_break, soon)
        self._reading = reading
        if not moved or seconds < (self._next_break if reading else self._next):
            return False
        across, up = abs(cursor[0] - pet[0]) / size, (pet[1] - cursor[1]) / size
        near = GAP < across <= self._rule.distance and -0.5 <= up <= self._rule.height
        return near and self._rng.random() < self._rule.chance

    def started(self, seconds):
        self._next = seconds + self._pause(self._rule.pause_minutes)
        self._next_break = seconds + self._pause(self._rule.study_pause_minutes)

    def _pause(self, pause):
        return self._rng.uniform(pause["from"], pause["to"]) * 60 / self.playful

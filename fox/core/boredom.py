"""Занятия от скуки: когда лисёнок сам начинает играть и во что."""

import random
from dataclasses import dataclass

from fox.core.pet import Motion, State


@dataclass(frozen=True)
class BoredomRule:
    pause_minutes: dict  # {from, to} — пауза между занятиями
    music_pause_minutes: dict  # то же для наушников
    after_busy_minutes: float
    bell_pause_seconds: float

    def __post_init__(self):
        for name in ("pause_minutes", "music_pause_minutes"):
            value = getattr(self, name)
            if not isinstance(value, dict) or set(value) != {"from", "to"}:
                raise ValueError(f"в разделе boredom {name} должно содержать from и to")
            if value["from"] > value["to"]:
                raise ValueError(f"в разделе boredom {name}: from не должно быть больше to")


class Boredom:
    """Выбирает занятие. Время — любые часы в секундах, идущие вперёд."""

    def __init__(self, rule, rng=None):
        self._rule = rule
        self._rng = rng or random.Random()
        self._next_game = self._next_music = None
        self._recent = ()  # два последних занятия, их пока не повторяем

    def pick(self, seconds, pet, half, headphones=False):
        """Чем заняться прямо сейчас или None. half — половина ширины рисунка лисёнка."""
        if self._next_game is None:
            self._next_game = self._after(seconds, self._rule.pause_minutes)
            self._next_music = self._after(seconds, self._rule.music_pause_minutes)
        if pet.busy:
            self.postpone(seconds)
            return None
        if pet.motion is not Motion.GROUND or pet.state is not State.STAND:
            return None
        if headphones and seconds >= self._next_music:
            self._next_music = self._after(seconds, self._rule.music_pause_minutes)
            return State.MUSIC
        if seconds >= self._next_game:
            self._next_game = self._after(seconds, self._rule.pause_minutes)
            return self._game(pet.room(half), half)
        return None

    def postpone(self, seconds):
        """Сейчас не до игр: и потом начнёт не сразу."""
        if self._next_game is not None:
            soon = seconds + self._rule.after_busy_minutes * 60
            self._next_game = max(self._next_game, soon)
            self._next_music = max(self._next_music, soon)

    def _after(self, seconds, pause):
        if not pause["to"]:
            return float("inf")  # выключено в balance.toml
        return seconds + self._rng.uniform(pause["from"], pause["to"]) * 60

    def _game(self, room, half):
        games = [State.TAIL, State.SNEEZE]
        if room >= 0:
            games.append(State.DIG)
        if room >= 2 * half:  # за бабочкой нужно пробежать хотя бы свой рост
            games.append(State.BUTTERFLY)
        fresh = [game for game in games if game not in self._recent]
        game = self._rng.choice(fresh or [g for g in games if g is not self._recent[-1]])
        self._recent = (*self._recent, game)[-2:]
        return game

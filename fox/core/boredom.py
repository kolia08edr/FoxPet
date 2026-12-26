"""Занятия от скуки: когда лисёнок сам начинает играть и во что."""

import random
from dataclasses import dataclass

from fox.core.pet import Motion, State

GAMES = (State.TAIL, State.SNEEZE, State.DIG, State.BUTTERFLY)


@dataclass(frozen=True)
class BoredomRule:
    pause_minutes: dict  # {from, to} — пауза между занятиями
    study_pause_minutes: dict  # то же, пока лисёнок сидит с книгой
    music_pause_minutes: dict  # то же для наушников
    after_busy_minutes: float
    bell_pause_seconds: float

    def __post_init__(self):
        for name in ("pause_minutes", "study_pause_minutes", "music_pause_minutes"):
            value = getattr(self, name)
            if not isinstance(value, dict) or set(value) != {"from", "to"}:
                raise ValueError(f"в разделе boredom {name} должно содержать from и to")
            if value["from"] > value["to"]:
                raise ValueError(f"в разделе boredom {name}: from не должно быть больше to")


class Boredom:
    """Выбирает занятие. Время — любые часы в секундах, идущие вперёд."""

    def __init__(self, rule, rng=None, playful=1.0):
        """playful — во сколько раз этот вид играет чаще обычного."""
        self._rule = rule
        self._rng = rng or random.Random()
        self.playful = playful
        self._next_game = self._next_break = self._next_music = None
        self._reading = False
        self._recent = ()  # два последних занятия, их пока не повторяем

    def pick(self, seconds, pet, half, headphones=False, may_leave_book=False):
        """Чем заняться прямо сейчас или None. half — половина ширины рисунка лисёнка.

        may_leave_book — идёт обычная учёба, а не фокус-сессия: от книги можно оторваться.
        """
        if self._next_game is None:
            self._next_music = self._after(seconds, self._rule.music_pause_minutes)
            self._plan_games(seconds)
        if may_leave_book != self._reading:  # только сел за книгу или закрыл её
            self._reading = may_leave_book
            self.postpone(seconds)
        if may_leave_book and pet.state is State.STUDY:
            if pet.motion is Motion.GROUND and seconds >= self._next_break:
                return self._game(seconds, pet, half)
            return None
        if pet.busy:
            self.postpone(seconds)
            return None
        if pet.motion is not Motion.GROUND or pet.state is not State.STAND:
            return None
        if headphones and seconds >= self._next_music:
            self._next_music = self._after(seconds, self._rule.music_pause_minutes)
            return State.MUSIC
        if seconds >= self._next_game:
            return self._game(seconds, pet, half)
        return None

    def postpone(self, seconds):
        """Сейчас не до игр: и потом начнёт не сразу."""
        if self._next_game is not None:
            soon = seconds + self._rule.after_busy_minutes * 60
            self._next_game = max(self._next_game, soon)
            self._next_break = max(self._next_break, soon)
            self._next_music = max(self._next_music, soon)

    def _after(self, seconds, pause, often=1.0):
        if not pause["to"]:
            return float("inf")  # выключено в balance.toml
        return seconds + self._rng.uniform(pause["from"], pause["to"]) * 60 / often

    def _plan_games(self, seconds):
        """Счёт общий: поиграл — и до следующего раза далеко, с книгой он или без."""
        self._next_game = self._after(seconds, self._rule.pause_minutes, self.playful)
        self._next_break = self._after(seconds, self._rule.study_pause_minutes, self.playful)

    def _game(self, seconds, pet, half):
        self._plan_games(seconds)
        games = [game for game in GAMES if pet.fits(game, half)]
        fresh = [game for game in games if game not in self._recent]
        game = self._rng.choice(fresh or [g for g in games if g is not self._recent[-1]])
        self._recent = (*self._recent, game)[-2:]
        return game

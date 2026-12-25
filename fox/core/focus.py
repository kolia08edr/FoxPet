"""Фокус-сессия: таймер, который идёт, только пока человек занят за ПК."""

from dataclasses import dataclass
from enum import Enum


@dataclass(frozen=True)
class FocusRule:
    minutes: float
    coins: float
    max_absence_minutes: float
    counts_from_minutes: float = 20

    @property
    def counts(self):
        """Идёт ли такая сессия в счёт достижений. Слишком короткая — нет."""
        return self.minutes >= self.counts_from_minutes


class FocusStatus(Enum):
    RUNNING = "running"
    WAITING = "waiting"  # таймер стоит: человека нет, игра или пауза учёта
    DONE = "done"
    LOST = "lost"  # таймер простоял слишком долго


class FocusSession:
    MAX_GAP = 15.0  # дольше между проверками — ПК спал, это время не считаем

    def __init__(self, rule, now):
        self._rule = rule
        self._last = now
        self._passed = 0.0
        self._away = 0.0  # сколько таймер стоит подряд
        self.status = FocusStatus.RUNNING

    @property
    def seconds_left(self):
        return max(self._rule.minutes * 60 - self._passed, 0.0)

    def update(self, now, present):
        if self.status in (FocusStatus.DONE, FocusStatus.LOST):
            return self.status
        # Часы могли перевести назад, тогда разница отрицательная.
        elapsed = max((now - self._last).total_seconds(), 0.0)
        self._last = now
        if present and elapsed <= self.MAX_GAP:
            self._passed += elapsed
            self._away = 0.0
            self.status = FocusStatus.RUNNING if self.seconds_left > 0 else FocusStatus.DONE
        else:
            self._away += elapsed
            lost = self._away > self._rule.max_absence_minutes * 60
            self.status = FocusStatus.LOST if lost else FocusStatus.WAITING
        return self.status

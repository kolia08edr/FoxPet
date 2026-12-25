"""Уровни героя и навыков, награда за перерывы."""

from dataclasses import dataclass
from datetime import timedelta

from fox.core.skills import Skill


@dataclass(frozen=True)
class Level:
    number: int
    current: float  # опыт, набранный на этом уровне
    needed: float  # сколько нужно до следующего


def level_for(experience, curve):
    number, left = 1, experience
    while left >= (needed := curve.first + curve.step * (number - 1)):
        left -= needed
        number += 1
    return Level(number, left, needed)


class Hero:
    """Снимок прогресса: опыт каждого навыка и всё, что из него следует."""

    def __init__(self, experience, balance):
        self.experience = {skill: experience.get(skill, 0.0) for skill in Skill}
        self._balance = balance

    @property
    def total(self):
        return sum(self.experience.values())

    @property
    def level(self):
        return level_for(self.total, self._balance.hero_levels)

    def skill_level(self, skill):
        return level_for(self.experience[skill], self._balance.skill_levels)

    @property
    def main_skill(self):
        """Самый развитый навык; None, пока опыта нет."""
        best = max(Skill, key=self.experience.get)
        return best if self.experience[best] > 0 else None


class BreakDetector:
    """Замечает перерывы: поработал, отошёл от ПК и вернулся."""

    def __init__(self, rule):
        self._rule = rule
        self.reset()

    def reset(self):
        self._work_start = None
        self._last_active = None

    @property
    def worked_minutes(self):
        """Сколько длится работа без перерыва."""
        if self._last_active is None:
            return 0.0
        return (self._last_active - self._work_start).total_seconds() / 60

    def update(self, now, idle_seconds, watching=False):
        """True, когда человек вернулся с засчитанного перерыва.

        watching — он без ввода смотрит видео или читает, то есть всё ещё за экраном.
        """
        active = now if watching else now - timedelta(seconds=idle_seconds)
        if self._last_active is None or active < self._work_start:
            self._work_start = self._last_active = active
            return False
        away = (active - self._last_active).total_seconds() / 60
        if away < self._rule.min_minutes:
            self._last_active = max(active, self._last_active)
            return False
        worked = self.worked_minutes
        self._work_start = self._last_active = active
        return worked >= self._rule.after_work_minutes and away <= self._rule.max_minutes

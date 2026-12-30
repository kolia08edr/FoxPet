"""Откуда берутся монеты: источники, множитель серии, сундук дня и находки. Без Qt и базы."""

import random
from dataclasses import dataclass
from enum import Enum

from fox.core.checks import check_range
from fox.core.i18n import number, tr
from fox.core.text import format_coins


class Source(str, Enum):
    USEFUL = "useful"
    CHEST = "chest"
    TASK = "task"
    QUEST = "quest"
    CUSTOM = "custom"
    FIND = "find"
    FOCUS = "focus"
    TRIP = "trip"
    LEVEL = "level"
    BOSS = "boss"
    ACHIEVEMENT = "achievement"


def source_name(source):
    return tr(f"source.{source.value}")


@dataclass(frozen=True)
class BonusRule:
    """Множитель серии: чем больше дней подряд, тем больше монет."""

    per_day: float
    maximum: float

    def __post_init__(self):
        if self.maximum < 1:
            raise ValueError(tr("error.at_least_one", section="bonus", name="maximum"))

    def factor(self, streak):
        return min(1 + self.per_day * streak, self.maximum)


@dataclass(frozen=True)
class ChestRule:
    minutes: float  # 0 — сундуков нет
    coins: dict  # {from, to} до множителя

    def __post_init__(self):
        check_range("chest", "coins", self.coins)

    def roll(self, factor, rng=random):
        return round(rng.randint(round(self.coins["from"]), round(self.coins["to"])) * factor)


@dataclass(frozen=True)
class FindRule:
    coins_per_day: float  # 0 — находок нет
    coins: dict  # {from, to} — сколько стоит одна
    pause_minutes: dict  # {from, to} — полезного времени между находками
    lie_seconds: float

    def __post_init__(self):
        check_range("finds", "coins", self.coins)
        check_range("finds", "pause_minutes", self.pause_minutes)


@dataclass(frozen=True)
class TaskRule:
    coins: float  # 0 — заданий нет


class Finds:
    """Когда питомцу пора выкопать монетку. Считает только полезное время, а не часы на стене."""

    def __init__(self, rule, rng=None):
        self._rule = rule
        self._rng = rng or random.Random()
        self._left = 0.0
        self.plan()

    def plan(self):
        """Следующая будет через новую паузу."""
        pause = self._rule.pause_minutes
        self._left = self._rng.uniform(pause["from"], pause["to"]) * 60

    def hurry(self):
        self._left = 0.0

    def work(self, seconds):
        self._left -= max(seconds, 0.0)

    @property
    def due(self):
        return bool(self._rule.coins_per_day) and self._left <= 0

    def value(self):
        coins = self._rule.coins
        return self._rng.randint(round(coins["from"]), round(coins["to"]))


def factor_text(factor):
    """«×1,5»"""
    return f"×{number(factor)}"


def income_text(income):
    """«Сегодня 43 монеты: сундук 22, полезное время 11, ...» — от большего к меньшему."""
    shown = {source: round(coins) for source, coins in income.items() if round(coins)}
    if not shown:
        return tr("hero.coins_empty")
    rows = sorted(shown.items(), key=lambda item: -item[1])
    total = round(sum(income.values()))
    return tr("hero.coins_today", coins=format_coins(total), rows=", ".join(
        tr("hero.coins_row", name=source_name(source), n=coins) for source, coins in rows
    ))

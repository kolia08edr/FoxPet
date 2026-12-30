"""Квесты и серии дней."""

from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import Enum

from fox.core.categories import Category
from fox.core.i18n import tr, tx
from fox.core.skills import Skill


class Repeat(str, Enum):
    DAY = "day"
    WEEK = "week"
    ONCE = "once"


def repeat_name(repeat):
    return tr(f"repeat.{repeat.value}")


@dataclass(frozen=True)
class Quest:
    """Цель — минуты в категории или число перерывов. Без цели квест отмечают вручную."""

    id: str
    title: str
    repeat: Repeat
    skill: Skill
    experience: float
    category: Category | None = None
    minutes: float = 0
    breaks: int = 0

    @property
    def name(self):
        """Свой квест пользователь назвал сам, его не переводим."""
        return self.title if self.manual else tx(self.title)

    @property
    def manual(self):
        return self.category is None and not self.breaks

    @property
    def target(self):
        return self.breaks or self.minutes * 60

    def progress(self, totals, breaks):
        """Сколько сделано за период: секунды или перерывы."""
        return breaks if self.breaks else totals.get(self.category, 0)


def period_key(repeat, day):
    """Имя периода: за один период квест выполняется один раз."""
    if repeat is Repeat.DAY:
        return day.isoformat()
    if repeat is Repeat.WEEK:
        year, week, _ = day.isocalendar()
        return f"{year}-W{week:02}"
    return "once"


def period_range(repeat, day):
    """Первый и последний день периода."""
    if repeat is Repeat.WEEK:
        monday = day - timedelta(days=day.weekday())
        return monday, monday + timedelta(days=6)
    return day, day


@dataclass(frozen=True)
class Streak:
    """Серия дней, в которые набралось достаточно полезного времени."""

    since: date  # день первого запуска: до него грустить не о чем
    count: int = 0
    best: int = 0
    last: date | None = None

    def mark(self, day):
        if self.last is not None and day <= self.last:
            return self
        count = self.count + 1 if self.last == day - timedelta(days=1) else 1
        return replace(self, count=count, best=max(count, self.best), last=day)

    def current(self, today):
        """Серия не прервана, пока не закончился сегодняшний день."""
        alive = self.last is not None and self.last >= today - timedelta(days=1)
        return self.count if alive else 0

    def days_idle(self, today):
        return (today - (self.last or self.since)).days

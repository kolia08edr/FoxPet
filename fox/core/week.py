"""Итоги недели: что в них входит и какими словами. Без Qt и базы."""

from dataclasses import dataclass
from datetime import date, timedelta

from fox.core.i18n import tr
from fox.core.quests import Streak
from fox.core.text import format_brief

SMALL_CHANGE = 30 * 60  # разница меньше получаса — столько же
CALM_WEEK = 3 * 3600  # меньше стольких секунд пользы — спокойная неделя


def monday_of(day):
    return day - timedelta(days=day.weekday())


@dataclass(frozen=True)
class Week:
    """None вместо числа — в базе этого за ту неделю нет, и на карточке этого не будет."""

    monday: date
    useful: tuple  # полезные секунды по дням, 7 чисел
    today: date
    before: float | None = None  # полезные секунды неделей раньше
    skills: dict | None = None  # Skill -> опыт
    coins: int | None = None
    streak: int = 0  # самая длинная серия, которая шла на этой неделе
    quests: int = 0
    trips: int | None = None
    since: date | None = None  # навыки и походы считаются только с этого дня недели

    @property
    def total(self):
        return sum(self.useful)

    @property
    def finished(self):
        return self.today > self.monday + timedelta(days=6)

    @property
    def best(self):
        """Номер самого полезного дня или None."""
        return max(range(7), key=lambda i: self.useful[i]) if self.total else None


def best_streak(useful_days, needed, monday):
    """Самая длинная серия, хоть один день которой попал в эту неделю.

    useful_days — {день: полезные секунды} за всю историю, needed — сколько секунд нужно в день.
    """
    streak, best = None, 0
    for day in sorted(day for day, seconds in useful_days.items() if seconds >= needed):
        if day > monday + timedelta(days=6):
            break
        streak = (streak or Streak(since=day)).mark(day)
        if day >= monday:
            best = max(best, streak.count)
    return best


def headline(week):
    """Доброе слово о неделе. Слабую не ругает."""
    if not week.finished:
        return tr("week.goes_on")
    if not week.total:
        return tr("week.empty")
    if week.total < CALM_WEEK:
        return tr("week.calm")
    if week.before and week.total - week.before >= SMALL_CHANGE:
        return tr("week.better")
    return tr("week.good")


def comparison(week):
    """Сравнение с прошлой неделей или пустая строка, если сравнивать не с чем."""
    if week.before is None or not week.finished or not week.total:
        return ""
    change = week.total - week.before
    if abs(change) < SMALL_CHANGE:
        return tr("week.same")
    if change > 0:
        return tr("week.more", time=format_brief(change))
    return tr("week.less", time=format_brief(week.before))

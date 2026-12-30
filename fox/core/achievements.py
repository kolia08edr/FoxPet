"""Достижения: серии дней, победы над боссами, фокус-сессии и перерывы."""

from dataclasses import dataclass
from enum import Enum

from fox.core.i18n import tr, tx
from fox.core.text import format_coins, format_days


class AchievementKind(str, Enum):
    STREAK = "streak"
    BOSSES = "bosses"
    FOCUS = "focus"
    BREAKS = "breaks"


@dataclass(frozen=True)
class Achievement:
    id: str
    title: str
    kind: AchievementKind
    goal: int
    coins: float

    @property
    def name(self):
        return tx(self.title)

    @property
    def condition(self):
        if self.kind is AchievementKind.STREAK:
            return tr("achievement.streak", days=format_days(self.goal))
        if self.kind is AchievementKind.FOCUS:
            return tr("format.sessions", n=self.goal)
        if self.kind is AchievementKind.BREAKS:
            return tr("format.breaks", n=self.goal)
        return tr("achievement.bosses", bosses=tr("format.bosses", n=self.goal))


def newly_earned(achievements, facts, earned):
    """facts — {вид: сколько сделано за всё время}, earned — id уже полученных."""
    return [
        item for item in achievements
        if item.id not in earned and facts[item.kind] >= item.goal
    ]


def achievements_text(items):
    """Одно сообщение, сколько бы достижений ни получилось сразу."""
    title = tr("achievement.new", n=len(items))
    names = [tr("achievement.quoted", title=item.name) for item in items]
    lines = [", ".join(names[i:i + 2]) for i in range(0, len(names), 2)]
    coins = round(sum(item.coins for item in items))
    if coins:
        lines.append(tr("achievement.reward", coins=format_coins(coins)))
    return "\n".join([title, *lines])


def gift_text(item):
    return tr("achievement.gift", title=item.name)


def news_text(entry, achievements, items):
    """Сообщение о наградах на языке программы. Пустое, если их больше нет в balance.toml."""
    if isinstance(entry, str):  # осталось от версии 1.5.0: узнаём награды по названиям
        found = [item for item in achievements if f"«{item.title}»" in entry]
        gifts = [item for item in items if item.gift and f"«{item.title}»" in entry]
        return achievements_text(found) if found else gift_text(gifts[0]) if gifts else entry
    if "gift" in entry:
        return next((gift_text(item) for item in items if item.id == entry["gift"]), "")
    earned = [item for item in achievements if item.id in entry.get("achievements", ())]
    return achievements_text(earned) if earned else ""

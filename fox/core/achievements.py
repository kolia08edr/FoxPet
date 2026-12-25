"""Достижения: серии дней, победы над боссами, фокус-сессии и перерывы."""

from dataclasses import dataclass
from enum import Enum

from fox.core.text import format_coins, format_days, plural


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
    def condition(self):
        if self.kind is AchievementKind.STREAK:
            return f"Серия: {format_days(self.goal)}"
        if self.kind is AchievementKind.FOCUS:
            return plural(self.goal, "фокус-сессия", "фокус-сессии", "фокус-сессий")
        if self.kind is AchievementKind.BREAKS:
            return plural(self.goal, "перерыв", "перерыва", "перерывов")
        return f"Победить {plural(self.goal, 'босса', 'боссов', 'боссов')}"


def newly_earned(achievements, facts, earned):
    """facts — {вид: сколько сделано за всё время}, earned — id уже полученных."""
    return [
        item for item in achievements
        if item.id not in earned and facts[item.kind] >= item.goal
    ]


def achievements_text(items):
    """Одно сообщение, сколько бы достижений ни получилось сразу."""
    title = "Новое достижение!" if len(items) == 1 else f"Новые достижения: {len(items)}!"
    names = [f"«{item.title}»" for item in items]
    lines = [", ".join(names[i:i + 2]) for i in range(0, len(names), 2)]
    coins = round(sum(item.coins for item in items))
    if coins:
        lines.append(f"Награда: {format_coins(coins)}")
    return "\n".join([title, *lines])


def gift_text(item):
    return f"С праздниками! Это тебе подарок: «{item.title}».\nСнять подарок можно в инвентаре."

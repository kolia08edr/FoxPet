"""Боссы: большие цели, которым час подготовки наносит урон."""

from dataclasses import dataclass, replace

from fox.core.categories import Category


@dataclass(frozen=True)
class Boss:
    id: int
    title: str
    category: Category
    health: float
    damage: float = 0.0
    defeated: bool = False
    reward: str | None = None  # id вещи, полученной за победу

    @property
    def left(self):
        return max(self.health - self.damage, 0.0)


@dataclass(frozen=True)
class Victory:
    boss: Boss
    item_title: str | None  # None, если все редкие вещи уже собраны
    coins: float


def strike(bosses, category, damage):
    """Бьёт первого живого босса категории; остаток урона достаётся следующему.

    Возвращает только изменившихся боссов.
    """
    changed = []
    for boss in bosses:
        if damage <= 0:
            break
        if boss.defeated or boss.category is not category:
            continue
        dealt = min(damage, boss.left)
        damage -= dealt
        total = boss.damage + dealt
        # Копеечная погрешность сложения не должна оставлять босса в живых.
        changed.append(replace(boss, damage=total, defeated=total >= boss.health - 1e-6))
    return changed


def rare_reward(items, owned):
    """Первая редкая вещь, которой ещё нет."""
    return next((item for item in items if item.rare and item.id not in owned), None)

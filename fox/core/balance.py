"""Числа баланса из config/balance.toml."""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from fox.core.categories import Category
from fox.core.achievements import Achievement, AchievementKind
from fox.core.boredom import BoredomRule
from fox.core.character import CharacterRule
from fox.core.cursor import CursorRule
from fox.core.focus import FocusRule
from fox.core.income import BonusRule, ChestRule, FindRule, TaskRule
from fox.core.items import Evolution, Item, ItemKind
from fox.core.quests import Quest, Repeat
from fox.core.season import Season, parse_day
from fox.core.skills import Skill
from fox.core.sleep import SleepRule
from fox.core.trips import Length, LengthRule
from fox.paths import CONFIG_DIR

BALANCE_PATH = CONFIG_DIR / "balance.toml"


class BalanceError(ValueError):
    """В файле баланса ошибка; текст понятен пользователю."""


@dataclass(frozen=True)
class Gain:
    skill: Skill
    per_hour: float


@dataclass(frozen=True)
class BreakRule:
    experience: float
    after_work_minutes: float
    min_minutes: float
    max_minutes: float


@dataclass(frozen=True)
class LevelCurve:
    first: float
    step: float


@dataclass(frozen=True)
class CoinRule:
    per_useful_hour: float
    per_level: float
    boss: float
    quest_day: float
    quest_week: float
    quest_once: float

    def quest(self, repeat):
        return getattr(self, f"quest_{repeat.value}")


@dataclass(frozen=True)
class Balance:
    gains: dict  # Category -> Gain
    breaks: BreakRule
    focus: FocusRule
    character: CharacterRule
    cursor: CursorRule
    boredom: BoredomRule
    sleep: SleepRule
    trips: dict  # Length -> LengthRule
    trips_enabled: bool
    bonus: BonusRule
    chest: ChestRule
    finds: FindRule
    task: TaskRule
    change_price: float  # сколько монет стоит сменить питомца
    hero_levels: LevelCurve
    skill_levels: LevelCurve
    quests: tuple
    custom_experience: dict  # Repeat -> опыт за собственный квест
    custom_rewarded: float  # сколько своих квестов в день приносят награду
    custom_coins: float  # и сколько монет они дают самое большее
    streak_minutes: float
    sad_after_days: float
    coins: CoinRule
    damage_per_hour: float
    evolution: Evolution
    items: tuple
    achievements: tuple
    holidays: Season

    def earned_coins(self, category, seconds):
        return self.coins.per_useful_hour * seconds / 3600 if category in self.gains else 0.0

    def useful_seconds(self, totals):
        """Время в категориях, которые развивают навыки."""
        return sum(seconds for category, seconds in totals.items() if category in self.gains)

    def experience(self, category, seconds):
        """(навык, опыт) или None, если категория опыта не даёт."""
        gain = self.gains.get(category)
        return (gain.skill, gain.per_hour * seconds / 3600) if gain else None


def load_balance(path=BALANCE_PATH):
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
        balance = Balance(
            gains={
                Category(name): Gain(Skill(item["skill"]), _number(item["per_hour"]))
                for name, item in data["experience"].items()
            },
            breaks=BreakRule(**{k: _number(v) for k, v in data["breaks"].items()}),
            focus=FocusRule(**{k: _number(v) for k, v in data["focus"].items()}),
            character=_section(CharacterRule, "character", data["character"]),
            cursor=_section(CursorRule, "cursor", data["cursor"]),
            boredom=_section(BoredomRule, "boredom", data["boredom"]),
            sleep=_section(SleepRule, "sleep", data["sleep"]),
            trips={
                length: _section(LengthRule, f"trips.{length.value}", data["trips"][length.value])
                for length in Length
            },
            trips_enabled=bool(_number(data["trips"]["enabled"])),
            bonus=_section(BonusRule, "bonus", data["bonus"]),
            chest=_section(ChestRule, "chest", data["chest"]),
            finds=_section(FindRule, "finds", data["finds"]),
            task=_section(TaskRule, "daily_task", data["daily_task"]),
            change_price=_number(data["species"]["change_price"]),
            hero_levels=_curve(data["levels"]["hero"]),
            skill_levels=_curve(data["levels"]["skill"]),
            quests=tuple(_quest(item) for item in data["quests"]),
            custom_experience={r: _number(data["custom_quests"][r.value]) for r in Repeat},
            custom_rewarded=_number(data["custom_quests"]["rewarded_per_day"]),
            custom_coins=_number(data["custom_quests"]["coins_per_day"]),
            streak_minutes=_number(data["streak"]["useful_minutes"]),
            sad_after_days=_number(data["streak"]["sad_after_days"]),
            coins=CoinRule(**{k: _number(v) for k, v in data["coins"].items()}),
            damage_per_hour=_number(data["bosses"]["damage_per_hour"]),
            evolution=Evolution(**{k: _number(v) for k, v in data["evolution"].items()}),
            items=tuple(_item(item) for item in data["items"]),
            achievements=tuple(_achievement(item) for item in data["achievements"]),
            holidays=Season(
                parse_day(data["holidays"]["first_day"]), parse_day(data["holidays"]["last_day"])
            ),
        )
        if balance.damage_per_hour <= 0:
            raise ValueError("damage_per_hour должно быть больше нуля")
        if balance.focus.minutes <= 0:
            raise ValueError("в разделе focus minutes должно быть больше нуля")
        if len({item.id for item in balance.items}) < len(balance.items):
            raise ValueError("у двух вещей одинаковый id")
        if len({item.id for item in balance.achievements}) < len(balance.achievements):
            raise ValueError("у двух достижений одинаковый id")
        if len({quest.id for quest in balance.quests}) < len(balance.quests):
            raise ValueError("у двух квестов одинаковый id")
    except KeyError as error:
        raise BalanceError(f"не хватает раздела или числа {error}") from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise BalanceError(str(error)) from error
    return balance


def _curve(data):
    curve = LevelCurve(_number(data["first"]), _number(data["step"]))
    if curve.first <= 0:
        raise ValueError("first в разделе levels должно быть больше нуля")
    return curve


def _quest(data):
    quest = Quest(
        id=str(data["id"]),
        title=str(data["title"]),
        repeat=Repeat(data["repeat"]),
        skill=Skill(data["skill"]),
        experience=_number(data["experience"]),
        category=Category(data["category"]) if "category" in data else None,
        minutes=_number(data.get("minutes", 0)),
        breaks=int(_number(data.get("breaks", 0))),
    )
    if quest.repeat is Repeat.ONCE or not quest.target or (quest.minutes and quest.manual):
        raise ValueError(f"у квеста «{quest.title}» нет цели или неверный repeat")
    return quest


def _item(data):
    rare, gift = bool(data.get("rare", False)), bool(data.get("gift", False))
    return Item(
        id=str(data["id"]),
        title=str(data["title"]),
        kind=ItemKind(data["kind"]),
        price=0 if rare or gift else _number(data["price"]),
        rare=rare,
        gift=gift,
    )


def _achievement(data):
    goal = data["goal"]
    if isinstance(goal, bool) or not isinstance(goal, int) or goal < 1:
        raise ValueError(f"goal достижения должно быть целым числом от 1, а не {goal!r}")
    return Achievement(
        id=str(data["id"]),
        title=str(data["title"]),
        kind=AchievementKind(data["kind"]),
        goal=goal,
        coins=_number(data["coins"]),
    )


def _section(rule, name, data):
    needed = {field.name for field in fields(rule)}
    if missing := sorted(needed - set(data)):  # например, вернули файл из прошлой версии
        raise ValueError(f"в разделе {name} не хватает: {', '.join(missing)}")
    return rule(**{key: _numbers(value) for key, value in data.items()})


def _numbers(value):
    """Число или набор чисел: { rare = 45, usual = 20, often = 8 }."""
    if isinstance(value, dict):
        return {name: _number(item) for name, item in value.items()}
    return _number(value)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"нужно число не меньше нуля, а не {value!r}")
    return value

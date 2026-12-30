"""Числа баланса из config/balance.toml."""

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from fox.core.categories import Category
from fox.core.achievements import Achievement, AchievementKind
from fox.core.boredom import BoredomRule
from fox.core.character import CharacterRule
from fox.core.checks import check_number
from fox.core.cursor import CursorRule
from fox.core.focus import FocusRule
from fox.core.i18n import tr
from fox.core.income import BonusRule, ChestRule, FindRule, TaskRule
from fox.core.items import Evolution, Item, ItemKind
from fox.core.pair import PairRule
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
    pair: PairRule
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
                Category(name): Gain(Skill(item["skill"]), check_number(item["per_hour"]))
                for name, item in data["experience"].items()
            },
            breaks=BreakRule(**{k: check_number(v) for k, v in data["breaks"].items()}),
            focus=FocusRule(**{k: check_number(v) for k, v in data["focus"].items()}),
            character=_section(CharacterRule, "character", data["character"]),
            cursor=_section(CursorRule, "cursor", data["cursor"]),
            boredom=_section(BoredomRule, "boredom", data["boredom"]),
            sleep=_section(SleepRule, "sleep", data["sleep"]),
            pair=_pair(data.get("pair")),
            trips={
                length: _section(LengthRule, f"trips.{length.value}", data["trips"][length.value])
                for length in Length
            },
            trips_enabled=bool(check_number(data["trips"]["enabled"])),
            bonus=_section(BonusRule, "bonus", data["bonus"]),
            chest=_section(ChestRule, "chest", data["chest"]),
            finds=_section(FindRule, "finds", data["finds"]),
            task=_section(TaskRule, "daily_task", data["daily_task"]),
            change_price=check_number(data["species"]["change_price"]),
            hero_levels=_curve(data["levels"]["hero"]),
            skill_levels=_curve(data["levels"]["skill"]),
            quests=tuple(_quest(item) for item in data["quests"]),
            custom_experience={r: check_number(data["custom_quests"][r.value]) for r in Repeat},
            custom_rewarded=check_number(data["custom_quests"]["rewarded_per_day"]),
            custom_coins=check_number(data["custom_quests"]["coins_per_day"]),
            streak_minutes=check_number(data["streak"]["useful_minutes"]),
            sad_after_days=check_number(data["streak"]["sad_after_days"]),
            coins=CoinRule(**{k: check_number(v) for k, v in data["coins"].items()}),
            damage_per_hour=check_number(data["bosses"]["damage_per_hour"]),
            evolution=Evolution(**{k: check_number(v) for k, v in data["evolution"].items()}),
            items=tuple(_item(item) for item in data["items"]),
            achievements=tuple(_achievement(item) for item in data["achievements"]),
            holidays=Season(
                parse_day(data["holidays"]["first_day"]), parse_day(data["holidays"]["last_day"])
            ),
        )
        if balance.damage_per_hour <= 0:
            raise ValueError(tr("error.above_zero", section="bosses", name="damage_per_hour"))
        if balance.focus.minutes <= 0:
            raise ValueError(tr("error.above_zero", section="focus", name="minutes"))
        if len({item.id for item in balance.items}) < len(balance.items):
            raise ValueError(tr("error.same_items"))
        if len({item.id for item in balance.achievements}) < len(balance.achievements):
            raise ValueError(tr("error.same_achievements"))
        if len({quest.id for quest in balance.quests}) < len(balance.quests):
            raise ValueError(tr("error.same_quests"))
    except KeyError as error:
        raise BalanceError(tr("error.missing_number", name=error)) from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise BalanceError(str(error)) from error
    return balance


def _curve(data):
    curve = LevelCurve(check_number(data["first"]), check_number(data["step"]))
    if curve.first <= 0:
        raise ValueError(tr("error.above_zero", section="levels", name="first"))
    return curve


def _quest(data):
    quest = Quest(
        id=str(data["id"]),
        title=str(data["title"]),
        repeat=Repeat(data["repeat"]),
        skill=Skill(data["skill"]),
        experience=check_number(data["experience"]),
        category=Category(data["category"]) if "category" in data else None,
        minutes=check_number(data.get("minutes", 0)),
        breaks=int(check_number(data.get("breaks", 0))),
    )
    if quest.repeat is Repeat.ONCE or not quest.target or (quest.minutes and quest.manual):
        raise ValueError(tr("error.quest", title=quest.title))
    return quest


def _item(data):
    rare, gift = bool(data.get("rare", False)), bool(data.get("gift", False))
    return Item(
        id=str(data["id"]),
        title=str(data["title"]),
        kind=ItemKind(data["kind"]),
        price=0 if rare or gift else check_number(data["price"]),
        rare=rare,
        gift=gift,
    )


def _achievement(data):
    goal = data["goal"]
    if isinstance(goal, bool) or not isinstance(goal, int) or goal < 1:
        raise ValueError(tr("error.goal", value=repr(goal)))
    return Achievement(
        id=str(data["id"]),
        title=str(data["title"]),
        kind=AchievementKind(data["kind"]),
        goal=goal,
        coins=check_number(data["coins"]),
    )


def _pair(data):
    """Раздела нет в файлах до версии 1.6.0: тогда работают обычные числа."""
    if data is None:
        return PairRule()
    manners = {name: _numbers(value) for name, value in data.get("manners", {}).items()}
    numbers = {name: value for name, value in data.items() if name != "manners"}
    if unknown := set(numbers) - {field.name for field in fields(PairRule)}:
        raise ValueError(tr("error.unknown_field", section="pair", name=min(unknown)))
    return PairRule(**_numbers_of(numbers), **({"manners": manners} if manners else {}))


def _numbers_of(data):
    return {name: _numbers(value) for name, value in data.items()}


def _section(rule, name, data):
    needed = {field.name for field in fields(rule)}
    if missing := sorted(needed - set(data)):  # например, вернули файл из прошлой версии
        raise ValueError(tr("error.missing_fields", section=name, names=", ".join(missing)))
    return rule(**{key: _numbers(value) for key, value in data.items()})


def _numbers(value):
    """Число или набор чисел: { rare = 45, usual = 20, often = 8 }."""
    if isinstance(value, dict):
        return {name: check_number(item) for name, item in value.items()}
    return check_number(value)

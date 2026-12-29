"""Походы: сколько длятся, что питомец расскажет и что принесёт. Без Qt и базы."""

import tomllib
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from fox.core.species import CHOICE
from fox.core.text import format_coins, format_duration
from fox.paths import CONFIG_DIR

TRIPS_PATH = CONFIG_DIR / "trips.toml"
COMMON = "common"  # истории для вида, у которого нет своих
MIN_STORIES = 3
MAX_STORY = 160  # длиннее в облачко не помещается
RECENT = 6  # столько последних историй не повторяем
PLACES = (  # (доля пути, где он сейчас)
    (0.1, "на опушке, недалеко от дома"),
    (0.35, "на лесной тропинке"),
    (0.6, "у ручья, на привале"),
    (0.85, "на вершине холма"),
    (1.0, "уже на пути домой"),
)


class TripsError(ValueError):
    """В файле походов ошибка; текст понятен пользователю."""


class Length(str, Enum):
    SHORT = "short"
    MEDIUM = "medium"
    LONG = "long"


LENGTH_NAMES = {Length.SHORT: "Короткий", Length.MEDIUM: "Средний", Length.LONG: "Длинный"}


@dataclass(frozen=True)
class LengthRule:
    minutes: float
    coins: float
    souvenir_chance: float

    def __post_init__(self):
        if self.minutes <= 0:
            raise ValueError("в разделе trips minutes должно быть больше нуля")
        if self.souvenir_chance > 1:
            raise ValueError("в разделе trips souvenir_chance должно быть от 0 до 1")


class TripState(str, Enum):
    AWAY = "away"
    BACK = "back"  # добыча уже начислена, история ещё не рассказана
    TOLD = "told"


@dataclass(frozen=True)
class Trip:
    """Добыча и история известны с самого начала, чтобы выдать их ровно один раз."""

    length: Length
    needed: float  # секунд полезного времени
    coins: float
    story: str
    souvenir: str | None = None  # id
    done: float = 0.0
    state: TripState = TripState.AWAY
    id: int | None = None

    @property
    def left(self):
        return max(self.needed - self.done, 0.0)

    @property
    def share(self):
        return min(self.done / self.needed, 1.0)

    @property
    def place(self):
        return next(place for end, place in PLACES if self.share <= end)


@dataclass(frozen=True)
class Souvenir:
    id: str
    title: str
    about: str


@dataclass(frozen=True)
class TripTexts:
    stories: dict  # id вида -> истории
    souvenirs: tuple

    def of(self, species):
        texts = self.stories.get(species.id) or self.stories[COMMON]
        return tuple(species.agree(text) if CHOICE.search(text) else text for text in texts)

    def souvenir(self, souvenir_id):
        return next((item for item in self.souvenirs if item.id == souvenir_id), None)


def plan_trip(length, rule, stories, souvenirs, recent, owned, rng):
    """Собирает поход. recent — прошлые истории от новой к старой, owned — {id сувенира: число}.

    Сначала достаются сувениры, которых ещё нет.
    """
    skipped = set(recent[:min(RECENT, len(stories) - 1)])
    story = rng.choice([text for text in stories if text not in skipped] or list(stories))
    souvenir = None
    if souvenirs and rng.random() < rule.souvenir_chance:
        new = [item for item in souvenirs if item.id not in owned]
        souvenir = rng.choice(new or list(souvenirs)).id
    return Trip(length, rule.minutes * 60, rule.coins, story, souvenir)


def left_text(seconds):
    """Остаток похода. Меньше минуты не бывает: он вот-вот вернётся."""
    return format_duration(max(seconds, 60)).removesuffix(" 0 мин")  # «1 ч»


def loot_text(trip, souvenir=None):
    """«35 монет и сувенир «Компас»»"""
    coins = format_coins(round(trip.coins))
    return f"{coins} и сувенир «{souvenir.title}»" if souvenir else coins


def load_trips(path=TRIPS_PATH):
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
        souvenirs = tuple(
            Souvenir(str(item["id"]), str(item["title"]), str(item["about"]))
            for item in data.pop("souvenirs")
        )
        stories = {name: _stories(name, section) for name, section in data.items()}
        if COMMON not in stories:
            raise ValueError(f"не хватает раздела [{COMMON}]")
        if len({item.id for item in souvenirs}) < len(souvenirs):
            raise ValueError("у двух сувениров одинаковый id")
    except KeyError as error:
        raise TripsError(f"не хватает раздела или поля {error}") from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise TripsError(str(error)) from error
    return TripTexts(stories, souvenirs)


def _stories(name, section):
    texts = section["stories"]
    if not isinstance(texts, list) or not all(isinstance(t, str) and t.strip() for t in texts):
        raise ValueError(f"в разделе [{name}] stories — это список историй в кавычках")
    if len(set(texts)) < MIN_STORIES:
        raise ValueError(f"в разделе [{name}] нужно хотя бы {MIN_STORIES} разные истории")
    for text in texts:
        if len(text) > MAX_STORY:
            raise ValueError(f"в разделе [{name}] история длиннее {MAX_STORY} знаков: «{text[:40]}…»")
    return tuple(texts)

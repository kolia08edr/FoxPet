"""Вещи питомца и его внешний вид."""

from dataclasses import dataclass
from enum import Enum

from fox.core.i18n import tr, tx


class ItemKind(str, Enum):
    HAT = "hat"
    THING = "thing"
    HOUSE = "house"


def kind_name(kind):
    return tr(f"kind.{kind.value}")


@dataclass(frozen=True)
class Item:
    """Не продаются редкие вещи (дают за победу над боссом) и подарки (к праздникам)."""

    id: str
    title: str
    kind: ItemKind
    price: float = 0
    rare: bool = False
    gift: bool = False

    @property
    def name(self):
        return tx(self.title)

    @property
    def for_sale(self):
        return not self.rare and not self.gift


@dataclass(frozen=True)
class Body:
    """Чей это вид: папка рисунков в assets и сдвиг вещей относительно лисьей головы."""

    sprites: str = "sprites"
    hat_shift: tuple = (0, 0)
    thing_shift: tuple = (0, 0)


@dataclass(frozen=True)
class Look:
    """form — папка со спрайтами формы, '' — начальный вид. Остальное — id вещей."""

    form: str = ""
    hat: str | None = None
    thing: str | None = None
    house: str | None = None
    snow: bool = False  # снег на домике
    body: Body = Body()


@dataclass(frozen=True)
class Evolution:
    second_level: int
    third_level: int

    def form(self, level, main_skill):
        if main_skill is None or level < self.second_level:
            return ""
        return f"{main_skill.value}_{3 if level >= self.third_level else 2}"

"""Виды питомцев из config/species.toml. Новый вид — это папка рисунков и запись в этом файле."""

import re
import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from fox.core.items import Body
from fox.core.pet import PetConfig
from fox.core.text import format_coins
from fox.paths import CONFIG_DIR

SPECIES_PATH = CONFIG_DIR / "species.toml"
FIRST = "fox"  # этот вид у всех, кто завёл питомца до появления выбора
CASES = ("who", "of", "to", "whom", "by", "about")
FIELDS = {
    "id", "names", "gender", "description", "sprites", "hat_shift", "thing_shift",
    "playful", "drowsy", "motion", "phrases",
}
CHOICE = re.compile(r"\{([^{}|]*)\|([^{}|]*)\}")


class SpeciesError(ValueError):
    """В файле видов ошибка; текст понятен пользователю."""


@dataclass(frozen=True)
class Species:
    id: str
    names: dict  # падеж из CASES -> слово со строчной буквы
    female: bool
    description: str
    body: Body = Body()
    playful: float = 1.0  # во сколько раз чаще обычного играет
    drowsy: float = 1.0  # во сколько раз больше обычного спит
    motion: PetConfig = PetConfig()
    phrases: dict = field(default_factory=dict)  # свои фразы, см. fox/core/phrases.py

    @property
    def title(self):
        name = self.names["who"]
        return name[:1].upper() + name[1:]

    def agree(self, text):
        """«{сделал|сделала}» -> слово нужного рода."""
        return CHOICE.sub(lambda found: found[2 if self.female else 1], text)


def load_species(path=SPECIES_PATH):
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
        kinds = tuple(_species(item) for item in data["species"])
        if not kinds or kinds[0].id != FIRST:
            raise ValueError(f"первым должен идти вид {FIRST}")
        if len({kind.id for kind in kinds}) < len(kinds):
            raise ValueError("у двух видов одинаковый id")
    except KeyError as error:
        raise SpeciesError(f"не хватает раздела или поля {error}") from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise SpeciesError(str(error)) from error
    return kinds


def find_species(kinds, species_id):
    """Вид по id. Незнакомый (база побывала в более новой версии) заменяет лиса."""
    return next((kind for kind in kinds if kind.id == species_id), kinds[0])


def change_refusal(price, coins, focusing, away=False):
    """Почему сменить питомца сейчас нельзя. None — можно."""
    if away:
        return (
            "Питомец сейчас в походе. Сменить его можно, когда он вернётся. "
            "Позвать его домой раньше можно на вкладке «Герой»."
        )
    if focusing:
        return "Во время фокус-сессии сменить питомца нельзя."
    if coins < price:
        missing = round(price - coins)
        return f"Смена стоит {format_coins(round(price))}, не хватает ещё {missing}."
    return None


def _species(data):
    name = str(data["id"])
    if unknown := set(data) - FIELDS:
        raise ValueError(f"у вида {name} незнакомое поле {min(unknown)}")
    names = {case: str(data["names"][case]) for case in CASES}
    if data["gender"] not in ("m", "f"):
        raise ValueError(f"у вида {name} gender должно быть m или f")
    known = {item.name for item in fields(PetConfig)}
    motion = {
        key: tuple(map(_number, value)) if isinstance(value, list) else _number(value)
        for key, value in data.get("motion", {}).items()
    }
    if unknown := set(motion) - known:
        raise ValueError(f"у вида {name} в motion незнакомое поле {min(unknown)}")
    playful, drowsy = _number(data.get("playful", 1)), _number(data.get("drowsy", 1))
    if not playful or not drowsy:
        raise ValueError(f"у вида {name} playful и drowsy должны быть больше нуля")
    return Species(
        id=name,
        names=names,
        female=data["gender"] == "f",
        description=str(data["description"]),
        body=Body(str(data["sprites"]), _shift(data, "hat_shift"), _shift(data, "thing_shift")),
        playful=playful,
        drowsy=drowsy,
        motion=replace(PetConfig(), **motion),
        phrases=dict(data.get("phrases", {})),
    )


def _shift(data, name):
    x, y = data.get(name, (0, 0))
    return int(x), int(y)


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(f"нужно число не меньше нуля, а не {value!r}")
    return value

"""Виды питомцев из config/species.toml. Новый вид — это папка рисунков и запись в этом файле."""

import tomllib
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

from fox.core.checks import check_number
from fox.core.i18n import CHOICE, tr, tx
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
        name = self.word("who")
        return name[:1].upper() + name[1:]

    @property
    def about(self):
        return tx(self.description)

    def word(self, case):
        """Как его зовут в падеже из CASES, на языке программы."""
        return tx(self.names[case])

    def agree(self, text):
        """«{сделал|сделала}» -> слово нужного рода."""
        return CHOICE.sub(lambda found: found[2 if self.female else 1], text)


def load_species(path=SPECIES_PATH):
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
        kinds = tuple(_species(item) for item in data["species"])
        if not kinds or kinds[0].id != FIRST:
            raise ValueError(tr("error.first_kind", kind=FIRST))
        if len({kind.id for kind in kinds}) < len(kinds):
            raise ValueError(tr("error.same_species"))
    except KeyError as error:
        raise SpeciesError(tr("error.missing_field", name=error)) from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise SpeciesError(str(error)) from error
    return kinds


def find_species(kinds, species_id):
    """Вид по id. Незнакомый (база побывала в более новой версии) заменяет лиса."""
    return next((kind for kind in kinds if kind.id == species_id), kinds[0])


def change_refusal(price, coins, focusing, away=False):
    """Почему сменить питомца сейчас нельзя. None — можно."""
    if away:
        return tr("species.away")
    if focusing:
        return tr("species.focusing")
    if coins < price:
        missing = round(price - coins)
        return tr("species.poor", price=format_coins(round(price)), missing=missing)
    return None


def _species(data):
    name = str(data["id"])
    if unknown := set(data) - FIELDS:
        raise ValueError(tr("error.kind_field", kind=name, name=min(unknown)))
    names = {case: str(data["names"][case]) for case in CASES}
    if data["gender"] not in ("m", "f"):
        raise ValueError(tr("error.kind_gender", kind=name))
    known = {item.name for item in fields(PetConfig)}
    motion = {
        key: tuple(map(check_number, value)) if isinstance(value, list) else check_number(value)
        for key, value in data.get("motion", {}).items()
    }
    if unknown := set(motion) - known:
        raise ValueError(tr("error.kind_motion", kind=name, name=min(unknown)))
    playful, drowsy = check_number(data.get("playful", 1)), check_number(data.get("drowsy", 1))
    if not playful or not drowsy:
        raise ValueError(tr("error.kind_zero", kind=name))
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

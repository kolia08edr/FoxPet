"""Фразы питомца: общие из config/phrases.toml и свои у каждого вида из species.toml."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from string import Formatter

from fox.core.categories import normalize_program, split_list
from fox.core.character import PROGRAM_TOPICS, Topic
from fox.core.species import CHOICE, SpeciesError, load_species
from fox.paths import CONFIG_DIR

PHRASES_PATH = CONFIG_DIR / "phrases.toml"
FORMAT = 2  # с этим номером в файле только общие фразы, раньше там же были и лисьи
MAX_LENGTH = 120  # длиннее в облачко не помещается
INSERTS = {  # что можно вставить в фразы раздела
    Topic.STREAK_RISK: {"days", "left"},
    Topic.BOSS_LOW: {"boss"},
    Topic.CAN_BUY: {"item"},
}


class PhraseError(ValueError):
    """В файле фраз ошибка; текст понятен пользователю."""


@dataclass(frozen=True)
class Phrases:
    usual: dict  # Topic -> фразы
    gentle: dict  # Topic -> мягкие фразы: усталость, ночь, грусть
    programs: dict  # Topic -> имена программ

    def choices(self, topic, gentle=False):
        return (self.gentle[topic] if gentle else ()) or self.usual[topic]


def load_phrases(path=PHRASES_PATH, species=None, kinds=None):
    """Фразы для вида species, по умолчанию для лисы. kinds — все виды."""
    kinds = kinds or load_species()
    species = species or kinds[0]
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
    except tomllib.TOMLDecodeError as error:
        line = re.search(r"at line (\d+)", str(error))
        where = f"в строке {line[1]}" if line else "в конце файла"
        raise PhraseError(f"{where} не хватает кавычки, запятой или скобки ({error})") from error
    except UnicodeDecodeError as error:
        raise PhraseError("файл нужно сохранить в кодировке UTF-8") from error
    except OSError as error:
        raise PhraseError(f"файл не читается: {error}") from error
    # Файл прежней версии: лиса говорит только то, что в нём, а другие виды — без лисьих фраз.
    old = data.pop("format", None) != FORMAT
    foreign = {text for kind in kinds if kind.id != species.id for text in _own(kind)} if old else set()
    names = {topic.value: topic for topic in Topic}
    if unknown := set(data) - set(names):
        raise PhraseError(f"незнакомый раздел [{min(unknown)}]")
    usual, gentle, programs = {}, {}, {}
    for name, topic in names.items():
        section = data.get(name)
        if not isinstance(section, dict):
            raise PhraseError(f"не хватает раздела [{name}]")
        allowed = {"phrases", "gentle"} | ({"programs"} if topic in PROGRAM_TOPICS else set())
        if unknown := set(section) - allowed:
            raise PhraseError(f"в разделе [{name}] незнакомое поле {min(unknown)}")
        if "phrases" not in section:
            raise PhraseError(f"в разделе [{name}] не хватает поля phrases")
        own = {} if old and species is kinds[0] else _own_section(species, name)
        for result, key in ((usual, "phrases"), (gentle, "gentle")):
            result[topic] = ()
            shared = _texts(name, key, section.get(key, []), INSERTS.get(topic, set()), species)
            if section["phrases"]:  # пустой список — просьба молчать на эту тему
                shared = [text for text in shared if text not in foreign]
                result[topic] = tuple(dict.fromkeys([*shared, *own.get(key, ())]))
        if topic in PROGRAM_TOPICS:
            listed = section.get("programs")
            if not isinstance(listed, str):
                raise PhraseError(f"в разделе [{name}] programs — это имена через запятую в кавычках")
            programs[topic] = frozenset(map(normalize_program, split_list(listed)))
    return Phrases(usual, gentle, programs)


def check_species(kinds):
    """Проверяет свои фразы всех видов. Ошибка — SpeciesError."""
    for species in kinds:
        if unknown := set(species.phrases) - {topic.value for topic in Topic}:
            raise SpeciesError(f"у вида {species.id} незнакомый раздел phrases.{min(unknown)}")
        for name in species.phrases:
            try:
                _own_section(species, name)
            except PhraseError as error:
                raise SpeciesError(f"вид {species.id}: {error}") from error


def _own_section(species, name):
    section = species.phrases.get(name, {})
    if not isinstance(section, dict) or set(section) - {"phrases", "gentle"}:
        raise PhraseError(f"в разделе [{name}] нужны только поля phrases и gentle")
    inserts = INSERTS.get(Topic(name), set())
    return {key: _texts(name, key, value, inserts, species) for key, value in section.items()}


def _own(species):
    """Все свои фразы вида."""
    for name in species.phrases:
        for texts in _own_section(species, name).values():
            yield from texts


def _texts(section, field, value, inserts, species):
    where = f"в разделе [{section}], поле {field}"
    if not isinstance(value, list):
        raise PhraseError(f"{where}: нужен список фраз в квадратных скобках")
    result = []
    for text in value:
        if not isinstance(text, str) or not text.strip():
            raise PhraseError(f"{where}: каждая фраза пишется в кавычках и не бывает пустой")
        text = species.agree(text) if CHOICE.search(text) else text
        result.append(text)
        if len(text) > MAX_LENGTH:
            raise PhraseError(f"{where}: фраза длиннее {MAX_LENGTH} знаков: «{text[:40]}…»")
        try:
            parts = list(Formatter().parse(text))
        except ValueError:
            parts = [("", "", "", None)]
        for _, name, spec, conversion in parts:
            if name is not None and (name not in inserts or spec or conversion):
                known = ", ".join(f"{{{item}}}" for item in sorted(inserts)) or "вставок нет"
                raise PhraseError(f"{where}: лишние фигурные скобки в «{text}», здесь можно: {known}")
    return tuple(result)

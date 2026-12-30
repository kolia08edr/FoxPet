"""Язык программы. Тексты лежат в config/lang/<код>, поэтому новый язык — это новая папка.

ui.toml — надписи и сообщения: tr("раздел.имя"). content.toml — перевод текстов из файлов config
(фраз, историй, названий): tx(текст). Исходный текст служит им ключом: он же хранится в базе,
поэтому старые записи после смены языка показываются правильно, а текст, который изменил или
написал пользователь, остаётся как есть.
"""

import re
import tomllib
from datetime import timedelta

from fox.paths import CONFIG_DIR

LANG_DIR = CONFIG_DIR / "lang"
BASE = "ru"  # язык исходных текстов
FOREIGN = "en"  # для всех, чей язык Windows программе не знаком
CHOICE = re.compile(r"\{([^{}|]*)\|([^{}|]*)\}")  # {сделал|сделала}


class LanguageError(ValueError):
    """В файле языка ошибка; текст понятен пользователю."""


def _slavic(n):
    if n % 10 == 1 and n % 100 != 11:
        return "one"
    return "few" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "many"


PLURALS = {
    "slavic": _slavic,
    "one_other": lambda n: "one" if n == 1 else "other",  # английский, немецкий, испанский
    "zero_one_other": lambda n: "one" if n in (0, 1) else "other",  # французский
    "other": lambda n: "other",  # китайский, японский
}


class Language:
    def __init__(self, folder):
        self.code = folder.name
        data = _read(folder / "ui.toml")
        about = data.pop("language", {})
        self.name = str(about.get("name", self.code))
        self.windows = tuple(about.get("windows", (self.code,)))
        self.decimal = str(about.get("decimal", "."))
        self.plural = PLURALS.get(about.get("plural"), PLURALS["one_other"])
        self.texts = dict(_flat(data))
        self.content = {}
        if (folder / "content.toml").exists():
            for section in _read(folder / "content.toml").values():
                self.content.update({k: str(v) for k, v in section.items()})
        for source, text in list(self.content.items()):
            # В базе прошлых версий слово уже согласовано с родом питомца.
            if CHOICE.search(source):
                for gender in (1, 2):
                    self.content[CHOICE.sub(lambda found, g=gender: found[g], source)] = text


def _read(path):
    try:
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise LanguageError(f"{path.parent.name}/{path.name}: {error}") from error


def _flat(data, prefix=""):
    for key, value in data.items():
        if isinstance(value, dict) and not set(value) <= {"one", "few", "many", "other"}:
            yield from _flat(value, f"{prefix}{key}.")
        else:
            yield prefix + key, value


_loaded = {}
_current = BASE


def _language(code):
    if code not in _loaded:
        _loaded[code] = Language(LANG_DIR / code)
    return _loaded[code]


def languages():
    """{код: название}. Папка с ошибкой пропускается, русский идёт первым."""
    found = {}
    for folder in sorted(LANG_DIR.iterdir(), key=lambda path: (path.name != BASE, path.name)):
        if (folder / "ui.toml").exists():
            try:
                found[folder.name] = _language(folder.name).name
            except LanguageError:
                if folder.name == BASE:
                    raise
    return found


def use(code):
    """Включает язык. Незнакомый (папку убрали) заменяет русский."""
    global _current
    _language(BASE)
    _current = code if code in languages() else BASE
    return _current


def current():
    return _current


def language_for(windows):
    """Код языка программы для кода языка Windows, например «uk»."""
    for code in languages():
        if windows in _language(code).windows:
            return code
    return FOREIGN if FOREIGN in languages() else BASE


def tr(key, **values):
    """Надпись на текущем языке. Число n выбирает форму слова: 1 день, 2 дня, 5 дней."""
    language = _language(_current)
    text = language.texts.get(key)
    if text is None:
        language = _language(BASE)
        text = language.texts[key]
    if isinstance(text, dict):
        text = text.get(language.plural(values["n"])) or list(text.values())[-1]
    return text.format(**values) if values else text


def tx(text):
    """Перевод текста из файлов config. Если перевода нет, текст остаётся прежним."""
    return _language(_current).content.get(text, text) if text else text


def number(value, digits=2):
    """1.5 -> «1,5»"""
    text = f"{value:.{digits}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text.replace(".", _language(_current).decimal)


def grouped(value):
    """12345 -> «12 345»"""
    return f"{value:,}".replace(",", tr("format.thousands")) if abs(value) >= 10000 else str(value)


def weekday(day):
    return tr(f"format.weekday{day.weekday() + 1}")


def day_text(day):
    """«30 декабря»"""
    return tr("format.day", day=day.day, month=tr(f"format.month{day.month}"))


def short_day(day):
    """«30.12»"""
    return tr("format.short_day", day=day.day, month=day.month, name=tr(f"format.mon{day.month}"))


def full_day(day):
    """«30.12.2026»"""
    return tr("format.full_day", day=day.day, month=day.month, year=day.year,
              name=tr(f"format.mon{day.month}"))


def week_text(monday):
    """«21–27 декабря 2026»"""
    sunday = monday + timedelta(days=6)
    if monday.month == sunday.month:
        return tr("format.week", first=monday.day, last=sunday.day, year=sunday.year,
                  month=tr(f"format.month{sunday.month}"))
    return tr("format.week_across", first=day_text(monday), last=day_text(sunday), year=sunday.year)

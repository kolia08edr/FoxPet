"""Категории занятий и правила, по которым окно относится к категории."""

import re
from dataclasses import dataclass, replace
from enum import Enum

from fox.core.i18n import tr


class Category(str, Enum):
    STUDY = "study"
    CREATIVE = "creative"
    ORDER = "order"
    REST = "rest"
    GAMES = "games"
    OTHER = "other"


def category_name(category):
    return tr(f"category.{category.value}")


class IdleMode(str, Enum):
    """Какой порог бездействия действует для окна."""

    NORMAL = "normal"
    VIDEO = "video"
    READING = "reading"


def idle_mode_name(mode):
    return tr(f"idle.{mode.value}")


@dataclass(frozen=True)
class IdleLimits:
    """Сколько минут без ввода время ещё засчитывается."""

    normal: int = 3
    video: int = 30
    reading: int = 10

    def seconds(self, mode):
        return getattr(self, mode.value) * 60


def split_list(text):
    """«a, b» -> ["a", "b"]"""
    return [part.strip() for part in text.split(",") if part.strip()]


def normalize_program(name):
    name = name.strip().casefold()
    return name.removesuffix(".exe")


@dataclass(frozen=True)
class Rule:
    """programs и words — списки через запятую. Пустое поле подходит к чему угодно."""

    programs: str
    words: str
    category: Category
    idle_mode: IdleMode = IdleMode.NORMAL

    def matches(self, program, title):
        programs = {normalize_program(p) for p in split_list(self.programs)}
        words = split_list(self.words)
        if not programs and not words:
            return False
        if programs and normalize_program(program) not in programs:
            return False
        return not words or any(_has_word(title, word) for word in words)


def _has_word(title, word):
    """Ищет начало слова: «лекци» находит «Лекция», но «урок» не находит «Турок»."""
    boundary = r"(?<!\w)" if re.match(r"\w", word) else ""
    return re.search(boundary + re.escape(word), title, re.IGNORECASE) is not None


FALLBACK_RULE = Rule("", "", Category.OTHER)


def classify(rules, program, title):
    """Срабатывает первое подходящее правило сверху."""
    for rule in rules:
        if rule.matches(program, title):
            return rule
    return FALLBACK_RULE


DEFAULT_RULES = (
    Rule("", "лекци, урок, вебинар, lecture, tutorial, Stepik, Coursera", Category.STUDY, IdleMode.VIDEO),
    Rule("", "YouTube, Twitch, Netflix, Кинопоиск, Rutube", Category.REST, IdleMode.VIDEO),
    Rule("", ".pdf, .epub, .djvu", Category.STUDY, IdleMode.READING),
    Rule("Acrobat, AcroRd32, SumatraPDF", "", Category.STUDY, IdleMode.READING),
    Rule("Code, pycharm64, idea64, devenv", "", Category.STUDY),
    Rule("WINWORD, POWERPNT, Notion, Obsidian, Anki", "", Category.STUDY),
    Rule("Photoshop, Illustrator, Figma, Blender, krita, Aseprite, FL64", "", Category.CREATIVE),
    Rule("explorer, EXCEL, OUTLOOK, olk", "", Category.ORDER),
    Rule("", "Gmail, Календарь, Google Calendar", Category.ORDER),
    Rule("steam, steamwebhelper, EpicGamesLauncher, WorldOfTanks, wgc", "", Category.GAMES),
    Rule("vlc, mpc-hc64, Microsoft.Media.Player", "", Category.REST, IdleMode.VIDEO),
    Rule("Telegram, Discord, Spotify", "", Category.REST),
    # В самом конце: чат «Claude» в Telegram или видео о нём — всё ещё отдых.
    Rule("claude", "", Category.STUDY),
    Rule("", "Claude", Category.STUDY),
)


def default_rules(language="ru"):
    """Готовые правила для новой базы. Русские слова нужны, только если программа на русском."""
    if language == "ru":
        return DEFAULT_RULES
    return tuple(
        replace(rule, words=", ".join(w for w in split_list(rule.words) if not re.search("[А-яЁё]", w)))
        for rule in DEFAULT_RULES
    )


# Что один раз добавляется в базу прежних версий: правило, его программа и заголовок окна.
_ADDED_RULES = (
    (Rule("WINWORD", "", Category.STUDY), "winword", "Word"),
    (Rule("claude", "", Category.STUDY), "claude", "Claude"),
    (Rule("", "Claude", Category.STUDY), None, "Claude"),
)


def missing_rules(rules):
    """Новые готовые правила, программу или слово которых не охватывает ни одно из rules."""
    return [rule for rule, program, title in _ADDED_RULES
            if not any(_covers(own, program, title) for own in rules)]


def _covers(rule, program, title):
    programs = {normalize_program(p) for p in split_list(rule.programs)}
    if program in programs:
        return True
    if program and programs:
        return False  # правило о других программах
    return any(_has_word(title, word) for word in split_list(rule.words))

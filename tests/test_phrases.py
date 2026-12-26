"""Файл фраз: содержимое и понятные ошибки."""

import re
import textwrap
from datetime import date

import pytest

from fox.character_service import collect_facts, short
from fox.core.bosses import Boss
from fox.core.balance import load_balance
from fox.core.categories import Category
from fox.core.character import Topic
from fox.core.phrases import PHRASES_PATH, PhraseError, load_phrases
from fox.ui.bubble import CHAT_WIDTH

TEXT = PHRASES_PATH.read_text(encoding="utf-8")
PHRASES = load_phrases()
ALL = [t for part in (PHRASES.usual, PHRASES.gentle) for texts in part.values() for t in texts]


def test_every_topic_has_different_phrases():
    assert all(len(PHRASES.usual[topic]) >= 4 for topic in Topic)
    assert len(ALL) == len(set(ALL)) >= 118  # 18 прежних и около сотни новых


@pytest.mark.parametrize("text", ALL)
def test_phrase_fits_the_bubble_and_reads_well(text):
    assert len(textwrap.wrap(text, CHAT_WIDTH)) <= 3
    assert text == text.strip() and "  " not in text and text[-1] in ".!?…"
    assert not re.search(r"[A-Za-z]", re.sub(r"{\w+}|Ctrl\+Z", "", text))  # опечатки латиницей


@pytest.mark.parametrize("old, new, message", [
    ('"Опять баги? Я подержу фонарик.",', '"Опять баги? Я подержу фонарик.,', "в строке"),
    ("[petted]", "[pettedd]", "pettedd"),
    ("[petted]\nphrases", "[petted]\nphrase", "phrase"),
    ('"Всё, я {растаял|растаяла}."', "5", "petted"),
    ('"Всё, я {растаял|растаяла}."', '""', "petted"),
    ('"Всё, я {растаял|растаяла}."', '"{item}"', "фигурные скобки"),
    ('"Всё, я {растаял|растаяла}."', '"{"', "фигурные скобки"),
    ('"Всё, я {растаял|растаяла}."', '"' + "а" * 121 + '"', "длиннее"),
    ('programs = "vlc', 'program = "vlc', "video"),
])
def test_mistakes_are_explained(tmp_path, old, new, message):
    assert old in TEXT
    path = tmp_path / "phrases.toml"
    path.write_text(TEXT.replace(old, new), encoding="utf-8")
    with pytest.raises(PhraseError, match=message):
        load_phrases(path)


def test_missing_section_file_and_encoding(tmp_path):
    path = tmp_path / "phrases.toml"
    with pytest.raises(PhraseError, match="не читается"):
        load_phrases(path)
    path.write_text(TEXT[:TEXT.index("[woken]")], encoding="utf-8")
    with pytest.raises(PhraseError, match="woken"):
        load_phrases(path)
    path.write_text(TEXT, encoding="cp1251", errors="replace")
    with pytest.raises(PhraseError, match="UTF-8"):
        load_phrases(path)


def test_topic_can_be_silenced(tmp_path):
    path = tmp_path / "phrases.toml"
    path.write_text(re.sub(r"\[petted\]\nphrases = \[.*?\n\]", "[petted]\nphrases = []", TEXT,
                           flags=re.DOTALL), encoding="utf-8")
    phrases = load_phrases(path)
    assert phrases.choices(Topic.PETTED) == () and phrases.choices(Topic.HELD)


class Progress:
    """Подставные служба учёта, квесты и вещи."""

    worked_minutes = 10
    sad = False
    streak_minutes = 30
    items = load_balance().items

    def __init__(self, useful=600, streak=5, coins=0, bosses=()):
        self.day_facts = lambda: (useful, useful, 0, streak)
        self.coins = lambda: coins
        self.bosses = lambda: list(bosses)
        self.owned = lambda: {"scarf": True}


def facts(**values):
    progress = Progress(**values)
    return collect_facts(progress, progress, progress, load_balance().character)


def test_facts():
    assert (facts().days, facts().left, facts().day_done) == ("5 дней", "20 мин", False)
    assert facts(streak=1).days == ""
    done = facts(useful=1800)
    assert done.day_done and done.days == ""
    assert facts(coins=39).item == "Бандана" and facts(coins=10).item == ""
    assert facts(coins=10000).item == "Грибной домик"  # редкие и подарки не продаются
    boss = Boss(1, "Экзамен по высшей математике и физике", Category.STUDY, 100, 85)
    assert facts(bosses=[boss]).boss == short(boss.title) and len(short(boss.title)) <= 30
    assert facts(bosses=[Boss(1, "а", Category.STUDY, 100, 50)]).boss == ""

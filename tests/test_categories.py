import pytest

from fox.core.categories import (
    DEFAULT_RULES, Category, IdleLimits, IdleMode, Rule, classify,
)


@pytest.mark.parametrize("program, title, category", [
    ("chrome.exe", "Лекция 5. Матанализ - YouTube", Category.STUDY),
    ("chrome.exe", "Смешные коты - YouTube", Category.REST),
    ("chrome.exe", "конспект.pdf", Category.STUDY),
    ("Code.exe", "main.py", Category.STUDY),
    ("WorldOfTanks.exe", "WoT Client", Category.GAMES),
    ("explorer.exe", "Документы", Category.ORDER),
    ("unknown.exe", "что-то", Category.OTHER),
])
def test_default_rules(program, title, category):
    assert classify(DEFAULT_RULES, program, title).category is category


@pytest.mark.parametrize("typed", ["Code", "code.exe", " CODE.EXE ", "notepad, Code"])
def test_program_name_is_forgiving(typed):
    assert Rule(typed, "", Category.STUDY).matches("Code.exe", "")


def test_word_matches_only_from_its_start():
    rule = Rule("", "урок", Category.STUDY)
    assert rule.matches("a.exe", "Мой Урок 3")
    assert not rule.matches("a.exe", "Турок")


def test_program_and_words_must_both_match():
    rule = Rule("chrome", "wiki", Category.STUDY)
    assert rule.matches("chrome.exe", "Wikipedia")
    assert not rule.matches("chrome.exe", "Новости")
    assert not rule.matches("firefox.exe", "Wikipedia")


def test_empty_rule_matches_nothing():
    assert not Rule("", " , ", Category.GAMES).matches("a.exe", "b")


def test_first_rule_wins():
    rules = [Rule("a", "", Category.GAMES), Rule("a", "", Category.STUDY)]
    assert classify(rules, "a.exe", "").category is Category.GAMES


def test_idle_limits():
    limits = IdleLimits(normal=3, video=40, reading=12)
    assert [limits.seconds(m) for m in IdleMode] == [180, 2400, 720]

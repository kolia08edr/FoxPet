import pytest

from fox.core.categories import (
    DEFAULT_RULES, Category, IdleLimits, IdleMode, Rule, classify, missing_rules,
)


@pytest.mark.parametrize("program, title, category", [
    ("chrome.exe", "Лекция 5. Матанализ - YouTube", Category.STUDY),
    ("chrome.exe", "Смешные коты - YouTube", Category.REST),
    ("chrome.exe", "конспект.pdf", Category.STUDY),
    ("Code.exe", "main.py", Category.STUDY),
    ("WorldOfTanks.exe", "WoT Client", Category.GAMES),
    ("explorer.exe", "Документы", Category.ORDER),
    ("unknown.exe", "что-то", Category.OTHER),
    ("WINWORD.EXE", "Реферат - Word", Category.STUDY),
    ("claude.exe", "Claude", Category.STUDY),
    ("claude.exe", "", Category.STUDY),
    ("chrome.exe", "Разбор задачи - Claude - Google Chrome", Category.STUDY),
    ("chrome.exe", "Claude умеет всё - YouTube", Category.REST),
    ("Telegram.exe", "Claude", Category.REST),
])
def test_default_rules(program, title, category):
    assert classify(DEFAULT_RULES, program, title).category is category


WORD, CLAUDE, SITE = (
    Rule("WINWORD", "", Category.STUDY), Rule("claude", "", Category.STUDY),
    Rule("", "Claude", Category.STUDY),
)


@pytest.mark.parametrize("own, added", [
    ([], [WORD, CLAUDE, SITE]),
    (DEFAULT_RULES, []),
    ([rule for rule in DEFAULT_RULES if "laude" not in rule.programs + rule.words], [CLAUDE, SITE]),
    ([Rule("winword.exe", "", Category.ORDER)], [CLAUDE, SITE]),
    ([Rule("", "Word", Category.ORDER)], [CLAUDE, SITE]),
    ([Rule("Claude.exe, chrome", "", Category.REST)], [WORD, SITE]),
    ([Rule("", "claude", Category.CREATIVE)], [WORD]),  # окно программы тоже называется Claude
    ([Rule("chrome", "Claude", Category.REST)], [WORD, CLAUDE]),
    ([Rule("", "Claude Code", Category.REST)], [WORD, CLAUDE, SITE]),
    ([Rule("", "", Category.REST)], [WORD, CLAUDE, SITE]),
])
def test_only_missing_rules_are_added(own, added):
    assert missing_rules(own) == added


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

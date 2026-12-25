from datetime import datetime, timedelta

import pytest

from fox.core.balance import (
    BALANCE_PATH, BalanceError, BreakRule, LevelCurve, load_balance,
)
from fox.core.categories import Category
from fox.core.hero import BreakDetector, Hero, level_for
from fox.core.skills import Skill

CURVE = LevelCurve(60, 30)
RULE = BreakRule(experience=15, after_work_minutes=25, min_minutes=5, max_minutes=60)


@pytest.mark.parametrize("experience, number, current, needed", [
    (0, 1, 0, 60), (59.9, 1, 59.9, 60), (60, 2, 0, 90), (150, 3, 0, 120), (200, 3, 50, 120),
])
def test_levels(experience, number, current, needed):
    level = level_for(experience, CURVE)
    assert (level.number, level.current, level.needed) == (number, current, needed)


def test_hero_sums_skills():
    hero = Hero({Skill.INTELLECT: 40, Skill.ORDER: 50}, load_balance())
    assert hero.total == 90 and hero.level.number == 2
    assert hero.main_skill is Skill.ORDER
    assert hero.skill_level(Skill.HEALTH).number == 1


def test_new_hero_has_no_main_skill():
    assert Hero({}, load_balance()).main_skill is None


def test_shipped_balance():
    balance = load_balance()
    assert balance.experience(Category.STUDY, 1800) == (Skill.INTELLECT, 30)
    for category in (Category.REST, Category.GAMES, Category.OTHER):
        assert balance.experience(category, 3600) is None


@pytest.mark.parametrize("old, new", [
    ('skill = "order"', 'skill = "magic"'), ("per_hour = 60", 'per_hour = "много"'),
    ("first = 60", "first = 0"), ("step = 30", ""), ("[breaks]", "[breaks"),
    ("experience = 15", "experience = -1"),
])
def test_broken_balance_is_reported(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(BalanceError):
        load_balance(path)


class Day:
    """Часы и человек, который то работает, то отходит."""

    def __init__(self):
        self.now = datetime(2026, 12, 25, 12)
        self.detector = BreakDetector(RULE)
        self.breaks = 0

    def work(self, minutes):
        for _ in range(int(minutes * 20)):
            self.now += timedelta(seconds=3)
            self.breaks += self.detector.update(self.now, 0)
        return self

    def away(self, minutes, watching=False, asleep=False):
        for tick in range(1, int(minutes * 20) + 1):
            self.now += timedelta(seconds=3)
            if not asleep:
                self.breaks += self.detector.update(self.now, tick * 3, watching)
        return self


@pytest.mark.parametrize("away, count", [(3, 0), (6, 1), (59, 1), (70, 0)])
def test_break_length(away, count):
    assert Day().work(30).away(away).work(1).breaks == count


def test_break_is_given_only_on_return():
    assert Day().work(30).away(20).breaks == 0


def test_break_needs_work_before():
    assert Day().work(10).away(10).work(1).breaks == 0


def test_short_pauses_do_not_reset_work():
    assert Day().work(13).away(3).work(13).away(6).work(1).breaks == 1


def test_each_break_needs_new_work():
    assert Day().work(30).away(6).work(5).away(6).work(30).away(6).work(1).breaks == 2


def test_watching_video_is_not_a_break():
    assert Day().work(30).away(20, watching=True).work(1).breaks == 0


def test_break_while_pc_sleeps():
    assert Day().work(30).away(15, asleep=True).work(1).breaks == 1

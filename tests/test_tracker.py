from datetime import datetime, timedelta

import pytest

from fox.core.categories import Category, IdleLimits, IdleMode, Rule
from fox.core.tracker import (
    ActivityTracker, Observation, Sample, Status, StudyMood, is_excluded,
)

RULES = [
    Rule("editor", "", Category.STUDY),
    Rule("player", "", Category.REST, IdleMode.VIDEO),
    Rule("reader", "", Category.STUDY, IdleMode.READING),
]


class World:
    """Часы, счётчик и «база» в памяти."""

    def __init__(self, start=datetime(2026, 12, 25, 12)):
        self.now = start
        self.saved = []
        self.tracker = ActivityTracker(self.save, RULES, IdleLimits(3, 30, 10))

    def save(self, segment):
        if segment.id is None:
            segment.id = len(self.saved)
            self.saved.append(segment)

    def watch(self, seconds, program="editor.exe", idle=0.0, step=3):
        result = None
        for _ in range(int(seconds / step)):
            self.now += timedelta(seconds=step)
            sample = Sample(program, "", idle) if program else None
            result = self.tracker.observe(self.now, sample)
        return result

    def totals(self):
        self.tracker.flush()
        result = {}
        for segment in self.saved:
            result[segment.category] = result.get(segment.category, 0) + segment.seconds
        return result


@pytest.fixture
def world():
    world = World()
    world.tracker.observe(world.now, None)  # точка отсчёта
    return world


def test_counts_active_time(world):
    assert world.watch(600).status is Status.COUNTING
    assert world.totals() == {Category.STUDY: 600}
    assert len(world.saved) == 1


def test_each_program_gets_its_own_time(world):
    world.watch(60)
    world.watch(90, "player.exe")
    world.watch(30)
    assert world.totals() == {Category.STUDY: 90, Category.REST: 90}
    assert len(world.saved) == 3


@pytest.mark.parametrize("program, limit", [("editor", 180), ("reader", 600), ("player", 1800)])
def test_idle_limit_depends_on_rule(world, program, limit):
    assert world.watch(3, program, idle=limit).status is Status.COUNTING
    assert world.watch(300, program, idle=limit + 1).status is Status.IDLE
    assert sum(world.totals().values()) == 3


def test_real_idle_growth_stops_after_three_minutes(world):
    for second in range(3, 1200, 3):
        world.watch(3, idle=second)
    assert world.totals() == {Category.STUDY: 180}


def test_sleep_of_pc_is_not_counted(world):
    world.watch(30)
    world.now += timedelta(hours=8)
    world.watch(33)
    assert world.totals() == {Category.STUDY: 60}


def test_clock_moved_back_does_not_break_total(world):
    world.watch(30)
    world.now -= timedelta(hours=1)
    world.watch(33)
    assert world.totals() == {Category.STUDY: 60}


def test_skipped_window_is_not_counted(world):
    world.watch(30)
    assert world.watch(300, None).status is Status.SKIPPED
    world.watch(30)
    assert world.totals() == {Category.STUDY: 60}


def test_pause(world):
    world.watch(30)
    world.tracker.set_paused(True)
    assert world.watch(300).status is Status.PAUSED
    world.tracker.set_paused(False)
    world.watch(33)
    assert world.totals() == {Category.STUDY: 60}


def test_midnight_splits_segment():
    world = World(datetime(2026, 12, 25, 23, 59))
    world.tracker.observe(world.now, None)
    world.watch(120)
    world.tracker.flush()
    assert [s.start.day for s in world.saved] == [25, 26]
    assert sum(s.seconds for s in world.saved) == 120


def test_saves_regularly_without_flush(world):
    world.watch(33)
    assert world.saved


def test_forget_does_not_bring_history_back(world):
    world.watch(60)
    world.saved.clear()
    world.tracker.forget()
    world.watch(33)
    assert world.totals() == {Category.STUDY: 30}


def test_exclusions_ignore_case_and_extension():
    assert is_excluded(["KeePass"], "keepass.exe")
    assert not is_excluded(["KeePass"], "chrome.exe")


def test_study_mood_ignores_short_switches():
    mood = StudyMood(delay=15)
    now = datetime(2026, 12, 25)
    study = Observation(Status.COUNTING, "a", Category.STUDY)
    game = Observation(Status.COUNTING, "b", Category.GAMES)
    changes = []
    for index, seen in enumerate([study] * 3 + [game] + [study] * 10 + [game] * 2 + [study] + [game] * 10):
        if mood.update(now + timedelta(seconds=3 * index), seen):
            changes.append((index, mood.studying))
    assert changes == [(9, True), (22, False)]

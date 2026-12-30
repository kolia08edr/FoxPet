"""Фокус-сессия: таймер, бонус и зов на перерыв."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication

import fox.activity_service
from fox.activity_service import ActivityService
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category, Rule
from fox.core.focus import FocusRule, FocusSession, FocusStatus
from fox.core.reminders import BreakReminder, Preferences, focus_text
from fox.core.skills import Skill
from fox.core.species import load_species
from fox.core.text import format_clock
from fox.core.tracker import Sample
from fox.focus_service import FocusService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.reminder_service import ReminderService
from fox.storage.database import Database
from fox.ui.focus_box import FocusBox
from fox.ui.tray import Tray

NOON = datetime(2026, 12, 25, 12)
RULE = FocusRule(minutes=25, coins=5, max_absence_minutes=10)


# --- таймер -----------------------------------------------------------------


class Timer:
    def __init__(self):
        self.now = NOON
        self.session = FocusSession(RULE, NOON)

    def run(self, seconds, present=True, step=1):
        for _ in range(int(seconds / step)):
            self.now += timedelta(seconds=step)
            self.session.update(self.now, present)
        return self.session.status


def test_full_session():
    timer = Timer()
    assert timer.run(25 * 60 - 1) is FocusStatus.RUNNING
    assert timer.session.seconds_left == 1
    assert timer.run(1) is FocusStatus.DONE
    assert timer.run(60, present=False) is FocusStatus.DONE


def test_absence_stops_the_timer():
    timer = Timer()
    timer.run(60)
    assert timer.run(9 * 60, present=False) is FocusStatus.WAITING
    assert timer.session.seconds_left == 24 * 60
    assert timer.run(1) is FocusStatus.RUNNING
    # Отлучки не складываются: каждая считается заново.
    assert timer.run(9 * 60, present=False) is FocusStatus.WAITING


def test_long_absence_ends_the_session_for_good():
    timer = Timer()
    assert timer.run(10 * 60 + 1, present=False) is FocusStatus.LOST
    assert timer.run(3600) is FocusStatus.LOST


@pytest.mark.parametrize("minutes, status", [(5, FocusStatus.WAITING), (480, FocusStatus.LOST)])
def test_sleep_is_not_counted(minutes, status):
    timer = Timer()
    assert timer.run(minutes * 60, step=minutes * 60) is status
    assert timer.session.seconds_left == 25 * 60


def test_clock_moved_back_gives_nothing():
    timer = Timer()
    timer.run(60)
    timer.run(-3600, step=-3600)
    assert timer.session.seconds_left == 24 * 60


def test_format_clock():
    assert [format_clock(s) for s in (1500, 59.2, 7, 0)] == ["25:00", "1:00", "0:07", "0:00"]


def test_focus_text():
    assert "5 монет" in focus_text(5)
    assert "Бонус" not in focus_text(0)


def test_zero_minutes_in_balance_is_an_error(tmp_path):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    path = tmp_path / "balance.toml"
    path.write_text(text.replace("minutes = 25  ", "minutes = 0  "), encoding="utf-8")
    with pytest.raises(BalanceError, match="focus"):
        load_balance(path)


def test_reminder_does_not_repeat_the_call():
    reminder, preferences = BreakReminder(), Preferences(break_minutes=50)
    reminder.shown(48)
    due = [minute for minute in range(48, 100) if reminder.due(minute, preferences)]
    assert due == [68, 88]


# --- вместе со службами -----------------------------------------------------


class World:
    """Часы идут сами: spend() опрашивает службы каждую секунду, как настоящие таймеры."""

    def __init__(self, monkeypatch):
        world = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return world.now

        monkeypatch.setattr(fox.activity_service, "datetime", Clock)
        self.now = NOON
        self.idle = 0
        self.program = "Code.exe"
        self.can_show = True
        self.db = Database(":memory:")
        balance = load_balance()
        self.activity = ActivityService(self.db, balance, self._sample, lambda: self.idle)
        quests = QuestService(self.activity, self.db, balance, lambda: self.now.date())
        self.game = GameService(self.activity, quests, self.db, balance)
        self.focus = FocusService(self.activity, self.game, balance.focus, lambda: self.now)
        self.reminders = ReminderService(
            self.activity, quests, self.db, lambda: self.can_show, lambda: self.now, self.focus
        )
        self.reminders.set_preferences(Preferences(day_summary=False))
        self.said, self.bonuses = [], []
        self.reminders.reminded.connect(self.said.append)
        self.focus.completed.connect(self.bonuses.append)
        self.activity.tick()

    def _sample(self, is_excluded):
        return Sample(self.program, "", self.idle) if self.program else None

    def spend(self, minutes, away=False):
        for second in range(round(minutes * 60)):
            self.now += timedelta(seconds=1)
            self.idle = self.idle + 1 if away else 0
            if second % 3 == 2 and not self.activity.paused:
                self.activity.tick()
            self.focus.tick()

    def health(self):
        return self.db.experience().get(Skill.HEALTH, 0)


@pytest.fixture
def world(monkeypatch):
    QApplication.instance() or QApplication([])
    world = World(monkeypatch)
    yield world
    world.focus.stop()
    world.activity.stop()
    world.db.close()


def test_bonus_and_call_come_once(world):
    world.program = None  # чтобы монеты шли только от сессии
    world.focus.start()
    world.spend(25)
    assert not world.focus.active
    assert world.bonuses == [5] and world.db.coins() == 5
    assert len(world.said) == 1 and "Сессия закончена" in world.said[0]
    world.spend(5)
    assert world.db.coins() == 5 and len(world.said) == 1


def test_stopped_session_gives_nothing(world):
    world.program = None
    world.focus.start()
    world.spend(24)
    world.focus.stop()
    world.spend(5)
    assert (world.db.coins(), world.bonuses, world.said) == (0, [], [])


def test_break_after_session_grows_health_once(world):
    world.focus.start()
    world.spend(25)
    assert world.health() == 0  # сам зов здоровья не даёт
    world.spend(6, away=True)
    world.spend(1)
    assert world.health() == 15
    world.spend(3)
    assert world.health() == 15


def test_absent_user_gets_nothing(world):
    world.program = None
    world.focus.start()
    world.spend(60, away=True)
    assert not world.focus.active and world.focus.last_status is FocusStatus.LOST
    assert world.db.coins() == 0 and world.said == []


def test_timer_stands_in_games(world):
    world.program = "game.exe"
    world.activity.set_rules([])
    world.focus.start()
    world.spend(1)
    assert world.focus.seconds_left < 25 * 60  # неизвестная программа не мешает
    left = world.focus.seconds_left
    world.activity.set_rules([Rule("game.exe", "", Category.GAMES)])
    world.activity.tick()
    world.spend(2)
    assert world.focus.waiting and world.focus.seconds_left == left


def test_pause_stops_the_timer_and_then_the_session(world):
    world.focus.start()
    world.spend(1)
    world.activity.set_paused(True)
    world.spend(5)
    assert world.focus.waiting and world.focus.seconds_left == 24 * 60
    world.spend(6)
    assert not world.focus.active
    world.focus.start()  # на паузе новую не начать
    assert not world.focus.active
    world.activity.set_paused(False)


def test_call_waits_for_end_of_fullscreen(world):
    world.focus.start()
    world.can_show = False
    world.spend(26)
    assert world.bonuses == [5] and world.said == []
    world.can_show = True
    world.spend(1)
    assert len(world.said) == 1


def test_late_call_is_dropped_after_a_break(world):
    world.focus.start()
    world.can_show = False
    world.spend(25)
    world.spend(6, away=True)
    world.spend(1)
    world.can_show = True
    world.spend(1)
    assert world.said == []


def test_usual_reminder_waits_for_the_session(world):
    world.spend(40)
    world.focus.start()
    world.spend(24)  # обычное напоминание было бы на 50-й минуте
    assert world.said == []
    world.spend(15)
    assert len(world.said) == 1 and "Сессия закончена" in world.said[0]


def test_usual_reminder_returns_after_stop(world):
    world.spend(40)
    world.focus.start()
    world.spend(15)
    world.focus.stop()
    world.spend(1)
    assert len(world.said) == 1 and "Ты за ПК уже" in world.said[0]


# --- интерфейс --------------------------------------------------------------


def test_box_and_tray_show_the_same(world):
    box, tray = FocusBox(world.focus, lambda: "Лисёнок"), Tray(load_species()[0])
    world.focus.changed.connect(lambda: tray.show_focus(world.focus))
    tray.focus_toggled.connect(world.focus.toggle)
    tray.show_focus(world.focus)
    assert (box.time_label.text(), box.button.text()) == ("25:00", "Начать")

    box.button.click()
    world.spend(1)
    assert (box.time_label.text(), box.button.text()) == ("24:00", "Остановить")
    assert "24:00" in tray.focus_action.text() and "24:00" in tray.toolTip()

    tray.focus_action.trigger()
    assert not world.focus.active
    assert box.button.text() == "Начать" and tray.toolTip() == "Лисёнок"

    world.activity.set_paused(True)
    assert not box.button.isEnabled() and not tray.focus_action.isEnabled()
    world.activity.set_paused(False)
    assert box.button.isEnabled() and tray.focus_action.isEnabled()

"""Квесты, напоминания и автозапуск вместе с базой."""

import os
import wave
import winreg

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication

from fox.activity_service import ActivityService
from fox.core.balance import load_balance
from fox.core.categories import Category
from fox.core.quests import Repeat
from fox.core.reminders import Preferences
from fox.core.skills import Skill
from fox.core.tracker import Observation, Segment, Status
from fox.focus_service import FocusService
from fox.core.tasks import load_tasks
from fox.daily_service import DailyService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.reminder_service import ReminderService
from fox.reward_service import RewardService
from fox.storage.database import Database
from fox.system import autostart
from fox.system.sound import SOUNDS_DIR
from fox.core.i18n import tr
from fox.ui.quests_tab import QuestsTab

MONDAY = date(2026, 12, 21)


class World:
    def __init__(self):
        self.day = MONDAY
        self.db = Database(":memory:")
        self.balance = load_balance()
        self.activity = ActivityService(self.db, self.balance, lambda _: None, lambda: 0)
        self.quests = QuestService(self.activity, self.db, self.balance, lambda: self.day)
        self.completed, self.sad = [], []
        self.quests.completed.connect(lambda quest: self.completed.append(quest.id))
        self.quests.sad_changed.connect(self.sad.append)

    def spend(self, minutes, category=Category.STUDY):
        start = datetime.combine(self.day, datetime.min.time()).replace(hour=12)
        self.activity._save_segment(Segment("a.exe", category, start, start, minutes * 60))

    def state(self, id):
        return next(s for s in self.quests.states() if s.quest.id == id)


@pytest.fixture
def world():
    QApplication.instance() or QApplication([])
    world = World()
    yield world
    world.db.close()


def test_daily_quest_completes_once_a_day(world):
    world.spend(59)
    assert world.completed == []
    world.spend(1)
    world.spend(30)
    assert world.completed == ["study_day"]
    # 90 минут по 60 опыта в час и награда 20
    assert world.activity.hero.experience[Skill.INTELLECT] == pytest.approx(110)
    world.day += timedelta(days=1)
    assert not world.state("study_day").done
    world.spend(60)
    assert world.completed == ["study_day"] * 2


def test_weekly_quest_sums_days(world):
    for _ in range(5):
        world.spend(55)
        world.day += timedelta(days=1)
    world.spend(25)
    assert world.completed == ["study_week"]
    world.day += timedelta(days=2)
    assert world.state("study_week").progress == 0


def test_breaks_quest_gives_health(world):
    for _ in range(2):
        world.db.add_break(world.day, Skill.HEALTH, 15, world.balance)
        world.activity.progressed.emit(world.day)
    assert world.completed == ["breaks_day"]
    assert world.activity.hero.experience[Skill.HEALTH] == 40


def test_games_do_not_count(world):
    world.spend(600, Category.GAMES)
    assert world.completed == [] and world.quests.current_streak() == 0


def test_custom_quests(world):
    world.quests.add_custom("Стол", Repeat.ONCE, Skill.ORDER)
    world.quests.add_custom("Конспект", Repeat.DAY, Skill.INTELLECT)
    once, daily = [q for q in world.quests.quests() if q.manual]
    for quest in (once, once, daily):
        world.quests.complete_manual(quest)
    assert world.activity.hero.experience[Skill.ORDER] == 20
    world.day += timedelta(days=1)
    assert world.state(once.id).done and not world.state(daily.id).done
    world.quests.remove_custom(once)
    assert [q.id for q in world.quests.quests() if q.manual] == [daily.id]


def test_deleting_history_keeps_streak_and_does_not_reward_twice(world):
    world.day = date.today()
    world.spend(60)
    world.activity.clear_history()
    assert world.state("study_day").done and world.quests.current_streak() == 1
    world.spend(60)
    assert world.completed == ["study_day"]


def test_sadness_comes_and_goes(world):
    world.day += timedelta(days=2)
    world.quests.refresh_mood()
    assert world.sad == []
    world.day += timedelta(days=1)
    world.quests.refresh_mood()
    world.quests.refresh_mood()
    assert world.sad == [True]
    world.spend(30)
    assert world.sad == [True, False] and world.quests.current_streak() == 1


def test_streak_is_remembered(world):
    world.spend(30)
    again = QuestService(world.activity, world.db, world.balance, lambda: world.day)
    assert again.current_streak() == 1


@pytest.fixture
def reminders(world, monkeypatch):
    world.now = datetime(2026, 12, 21, 12)
    world.can_show = True
    world.worked = 0
    monkeypatch.setattr(ActivityService, "worked_minutes", property(lambda self: world.worked))
    service = ReminderService(
        world.activity, world.quests, world.db, lambda: world.can_show, lambda: world.now
    )
    world.said = []
    service.reminded.connect(world.said.append)
    world.check = lambda: service.check(Observation(Status.COUNTING, "a", Category.STUDY))
    return service


def test_break_reminder_waits_for_end_of_fullscreen(world, reminders):
    world.worked, world.can_show = 60, False
    world.check()
    assert world.said == []
    world.can_show = True
    world.check()
    world.check()
    assert len(world.said) == 1 and "1 ч 0 мин" in world.said[0]


def test_summary_is_shown_once_and_only_to_present_user(world, reminders):
    world.spend(60)
    world.now = world.now.replace(hour=21, minute=5)
    world.activity.idle = 300
    world.check()
    assert world.said == []
    world.activity.idle = 0
    world.check()
    world.check()
    assert len(world.said) == 1
    assert "с пользой: 1 ч 0 мин" in world.said[0] and "1 квест\n" in world.said[0]


def test_preferences_are_saved(world, reminders):
    preferences = Preferences(False, 30, False, "22:15", False)
    reminders.set_preferences(preferences)
    assert world.db.preferences() == preferences


def test_quests_tab(world):
    game = GameService(world.activity, world.quests, world.db, world.balance)
    focus = FocusService(world.activity, game, world.balance.focus)
    rewards = RewardService(
        world.activity, world.quests, game, focus,
        world.db, world.balance, lambda: True, lambda: world.day,
    )
    daily = DailyService(
        world.activity, world.quests, game, focus, world.db, world.balance, load_tasks(),
        lambda: world.day,
    )
    tab = QuestsTab(world.activity, world.quests, game, rewards, daily)
    tab.show()
    world.spend(30)
    tab.refresh()
    bar, _ = tab.rows["study_day"]
    assert bar.format() == "30 мин из 1 ч 0 мин" and "1 день" in tab.streak_label.text()
    tab.title_edit.setText("Зарядить ноутбук")
    tab.add_button.click()
    row = tab.rows["custom:1"][1]
    row.click()
    assert row.text() == tr("quests.done") and not row.isEnabled()
    skills = [tab.skill_box.itemData(i) for i in range(tab.skill_box.count())]
    assert Skill.HEALTH.value not in skills
    task, *_ = daily.task()
    assert tab.task_label.text() == task.title and tab.task_reward.text() == "+12 монет"
    tab.task_button.click()
    assert tab.task_label.text() == daily.task()[0].title != task.title
    assert not tab.task_button.isVisible()
    tab.close()


def test_autostart():
    key = r"Software\FoxPetTest"
    try:
        assert not autostart.is_enabled(key)
        autostart.set_enabled(True, key)
        assert autostart.is_enabled(key)
        assert "pythonw.exe" in autostart.command() and "main.py" in autostart.command()
        autostart.set_enabled(False, key)
        autostart.set_enabled(False, key)
        assert not autostart.is_enabled(key)
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


@pytest.mark.parametrize("name", ["quest", "level", "reminder"])
def test_sounds_exist_and_are_short(name):
    with wave.open(str(SOUNDS_DIR / f"{name}.wav")) as file:
        assert 0.1 < file.getnframes() / file.getframerate() < 1

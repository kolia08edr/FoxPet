"""Достижения, праздничный подарок и снег."""

import os
import sqlite3

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from PySide6.QtWidgets import QApplication

from fox.activity_service import ActivityService
from fox.core.achievements import AchievementKind, achievements_text, newly_earned
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category
from fox.core.items import ItemKind, Look
from fox.core.skills import Skill
from fox.core.season import Season, parse_day
from fox.core.tracker import Observation, Segment, Status
from fox.focus_service import FocusService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.reward_service import RewardService
from fox.storage.database import MIGRATIONS, Database
from fox.ui.achievement_box import AchievementBox
from fox.ui.inventory_tab import InventoryTab
from fox.ui.sprites import load_animations

BALANCE = load_balance()
SUMMER = date(2026, 7, 1)
HOLIDAY = date(2026, 12, 25)
STREAK, BOSSES = AchievementKind.STREAK, AchievementKind.BOSSES
FOCUS, BREAKS = AchievementKind.FOCUS, AchievementKind.BREAKS


# --- правила ----------------------------------------------------------------


@pytest.mark.parametrize("day, inside", [
    ((2026, 12, 19), False), ((2026, 12, 20), True), ((2026, 12, 31), True),
    ((2027, 1, 1), True), ((2027, 1, 14), True), ((2027, 1, 15), False), ((2027, 7, 1), False),
])
def test_holidays_cross_new_year(day, inside):
    assert (date(*day) in BALANCE.holidays) is inside


def test_season_inside_one_year():
    season = Season((3, 1), (3, 8))
    assert date(2027, 3, 8) in season and date(2027, 12, 31) not in season


def test_parse_day():
    assert parse_day("20.12") == (12, 20)
    for wrong in ("12-20", "32.01", "20.13", "", 20.12):
        with pytest.raises(ValueError):
            parse_day(wrong)


@pytest.mark.parametrize("old, new", [
    ('first_day = "20.12"', 'first_day = "20.13"'), ("goal = 7", "goal = 0"),
    ('id = "streak_7"', 'id = "streak_3"'),
])
def test_mistakes_in_balance(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(BalanceError):
        load_balance(path)


def test_steps():
    def ids(streak, bosses, earned=()):
        facts = {STREAK: streak, BOSSES: bosses, FOCUS: 0, BREAKS: 0}
        return [item.id for item in newly_earned(BALANCE.achievements, facts, earned)]

    assert ids(2, 0) == []
    assert ids(7, 1) == ["streak_3", "streak_7", "bosses_1"]
    assert ids(7, 1, {"streak_3", "bosses_1"}) == ["streak_7"]
    assert len(ids(100, 10)) == 9


def test_rewards_are_worth_less_than_the_shop():
    shop = sum(item.price for item in BALANCE.items)
    assert sum(item.coins for item in BALANCE.achievements) <= shop / 2


def test_text():
    first, second = BALANCE.achievements[:2]
    assert achievements_text([first]) == "Новое достижение!\n«Разгон»\nНаграда: 10 монет"
    assert "Новые достижения: 2!" in achievements_text([first, second])
    assert "30 монет" in achievements_text([first, second])


# --- служба -----------------------------------------------------------------


class World:
    def __init__(self, path, day=SUMMER):
        self.path, self.day = path, day
        self.open()

    def open(self):
        self.db = Database(self.path)
        self.activity = ActivityService(self.db, BALANCE, lambda _: None, lambda: 0)
        self.quests = QuestService(self.activity, self.db, BALANCE, lambda: self.day)
        self.game = GameService(self.activity, self.quests, self.db, BALANCE, lambda: self.day)
        self.now = datetime(2026, 7, 1, 12)
        self.focus = FocusService(self.activity, self.game, BALANCE.focus, lambda: self.now)
        self.can_show = True
        self.rewards = RewardService(
            self.activity, self.quests, self.game, self.focus, self.db, BALANCE,
            lambda: self.can_show, lambda: self.day,
        )
        self.said = []
        self.rewards.announced.connect(self.said.append)

    def focus_session(self, minutes=25):
        self.focus.start()
        for _ in range(minutes * 6):
            self.now += timedelta(seconds=10)
            self.focus.tick()

    def take_break(self):
        self.db.add_break(self.day, Skill.HEALTH, 15, load_balance())
        self.activity.progressed.emit(self.day)

    def restart(self):
        self.db.close()
        self.open()

    def look_around(self, status=Status.COUNTING):
        self.activity.observed.emit(Observation(status, "a.exe", Category.OTHER))

    def study(self, minutes=30):
        noon = datetime.combine(self.day, datetime.min.time()).replace(hour=12)
        self.activity._save_segment(Segment("a.exe", Category.STUDY, noon, noon, minutes * 60))

    def study_days(self, days):
        for _ in range(days):
            self.study()
            self.day += timedelta(days=1)

    def item(self, id):
        return next(item for item in BALANCE.items if item.id == id)


@pytest.fixture
def world(tmp_path):
    QApplication.instance() or QApplication([])
    world = World(tmp_path / "fox.db")
    yield world
    world.db.close()


def test_streak_is_rewarded_once_even_after_restart(world, monkeypatch):
    given = []
    add = Database.add_achievements
    monkeypatch.setattr(Database, "add_achievements", lambda self, items, *rest: (
        given.extend(item.id for item in items), add(self, items, *rest)))
    world.study_days(3)
    assert given == ["streak_3"]
    world.look_around()
    world.look_around()
    assert len(world.said) == 1 and "«Разгон»" in world.said[0]
    world.restart()
    world.study()
    world.look_around()
    assert given == ["streak_3"] and world.said == []


def test_coins_come_with_achievement(world):
    before = world.db.coins()
    items = BALANCE.achievements[:2]
    world.db.add_achievements(items, SUMMER)
    assert world.db.coins() == before + 30
    with pytest.raises(sqlite3.IntegrityError):
        world.db.add_achievements(items, SUMMER)
    assert world.db.coins() == before + 30 and world.db.news() == [{"achievements": [i.id for i in items]}]


def test_removed_boss_still_counts(world):
    for number in range(3):
        world.game.add_boss(str(number), Category.STUDY, 1)
        world.study(60)
        world.game.remove_boss(world.game.bosses()[0])
    assert world.db.victories(BALANCE.items) == 3
    assert {"bosses_1", "bosses_3"} <= world.db.earned()


def old_database(path, bosses=(), items=(), best=0):
    """База до достижений (версия 4)."""
    old = sqlite3.connect(path)
    old.executescript("".join(MIGRATIONS[:4]) + "PRAGMA user_version = 4;")
    old.executemany(
        "INSERT INTO bosses (title, category, health, damage, defeated, reward)"
        " VALUES ('x', 'study', 100, 100, 1, ?)", [(reward,) for reward in bosses])
    old.executemany("INSERT INTO inventory VALUES (?, 'hat', 0)", [(item,) for item in items])
    old.execute("UPDATE wallet SET coins = 7")
    old.execute("INSERT INTO settings VALUES ('streak', ?)", (
        f'{{"since": "2026-01-01", "count": 1, "best": {best}, "last": "2026-06-01"}}',))
    old.commit()
    old.close()


def test_past_merits_come_in_one_message(tmp_path, world):
    path = tmp_path / "old.db"
    # Один босс в списке, корона от него; медаль — от босса, которого уже удалили.
    old_database(path, bosses=["crown", None], items=["crown", "medal", "beanie"], best=8)
    past = World(path)
    assert past.db.victories(BALANCE.items) == 3
    assert past.db.earned() == {"streak_3", "streak_7", "bosses_1", "bosses_3"}
    assert past.db.coins() == 7 + 10 + 20 + 20 + 30
    past.look_around()
    assert len(past.said) == 1 and "Новые достижения: 4!" in past.said[0]
    past.restart()
    past.look_around()
    assert past.said == [] and past.db.coins() == 87
    past.db.close()


def test_history_deletion_keeps_achievements(world):
    world.study_days(3)
    earned = world.db.earned()
    world.activity.clear_history()
    world.restart()
    assert world.db.earned() == earned == {"streak_3"}


@pytest.mark.parametrize("obstacle", ["fullscreen", "focus", "paused", "away"])
def test_announcement_waits_and_survives_restart(world, obstacle):
    world.study_days(3)
    world.can_show = obstacle != "fullscreen"
    if obstacle == "focus":
        world.focus.start()
    world.activity.idle = 100 if obstacle == "away" else 0
    world.look_around(Status.PAUSED if obstacle == "paused" else Status.COUNTING)
    assert world.said == []
    world.restart()
    world.look_around()
    assert len(world.said) == 1


def test_full_focus_session_counts_once(world):
    world.focus_session(25)
    assert world.db.focus_sessions() == 1 and "focus_1" in world.db.earned()
    world.look_around()
    assert len(world.said) == 1 and "«Первый фокус»" in world.said[0]
    assert world.db.coins() == BALANCE.focus.coins + 10
    world.restart()
    world.focus_session(10)
    world.focus.stop()  # прерванная не считается
    assert world.db.focus_sessions() == 1
    world.focus_session(25)
    world.look_around()
    assert world.db.focus_sessions() == 2 and world.said == []


def test_short_sessions_do_not_count(world):
    world.focus.rule = replace(BALANCE.focus, minutes=1)
    world.focus_session(1)
    assert world.db.coins() == BALANCE.focus.coins  # бонус остаётся
    assert world.db.focus_sessions() == 0 and world.db.earned() == set()


def test_breaks_count_and_survive_history_deletion(world):
    for _ in range(4):
        world.take_break()
    world.activity.clear_history()
    world.restart()
    assert world.db.earned() == set()
    world.take_break()
    assert world.db.breaks_total() == 5 and world.db.earned() == {"breaks_5"}


def test_past_breaks_are_taken_from_history(tmp_path, world):
    path = tmp_path / "old.db"
    old_database(path)
    old = sqlite3.connect(path)
    old.executemany("INSERT INTO breaks (day) VALUES (?)", [("2026-06-01",)] * 6)
    old.commit()
    old.close()
    past = World(path)
    assert past.db.breaks_total() == 6 and past.db.earned() == {"breaks_5"}
    assert past.db.focus_sessions() == 0  # раньше сессии не записывались
    past.db.close()


# --- праздники --------------------------------------------------------------


def test_hat_is_given_once_and_stays(world):
    assert world.game.owned() == {}
    world.db.add_coins(40)
    world.game.buy(world.item("beanie"))
    world.game.toggle(world.item("beanie"))
    world.day = date(2026, 12, 20)
    world.look_around()  # праздник наступил, пока программа работала
    assert world.game.owned() == {"beanie": False, "santa_hat": True}
    assert world.game.look.hat == "santa_hat"
    assert len(world.said) == 1 and "Новогодняя шапка" in world.said[0]
    world.game.toggle(world.item("santa_hat"))
    for day in (HOLIDAY, SUMMER, date(2027, 12, 25)):
        world.day = day
        world.restart()
        world.look_around()
        assert world.game.owned()["santa_hat"] is False and world.said == []


def test_hat_cannot_be_bought(world):
    world.db.add_coins(1000)
    world.game.buy(world.item("santa_hat"))
    assert world.game.owned() == {}
    tab = InventoryTab(world.game)
    tab.show()
    button = tab.buttons["santa_hat"]
    assert not button.isEnabled() and button.text() == "Подарок к праздникам"
    tab.close()


def test_boss_does_not_give_the_hat(world):
    for number in range(5):
        world.game.add_boss(str(number), Category.STUDY, 1)
    world.study(300)
    assert "santa_hat" not in world.game.owned()


def test_snow_comes_and_goes_with_holidays(world):
    world.db.add_coins(100)
    world.game.buy(world.item("tent"))
    world.day = HOLIDAY
    world.look_around()
    assert not world.game.look.snow  # домик не поставлен
    world.game.toggle(world.item("tent"))
    assert world.game.look.snow
    world.day = date(2027, 1, 14)
    world.look_around()
    assert world.game.look.snow
    world.day = date(2027, 1, 15)
    world.look_around()
    assert not world.game.look.snow


@pytest.mark.parametrize("house", [
    item.id for item in BALANCE.items if item.kind is ItemKind.HOUSE
])
def test_snow_falls_only_on_the_house(world, house):
    dry = load_animations(32, Look(house=house))
    snowy = load_animations(32, Look(house=house, snow=True))

    def mask(pixmap):
        image = pixmap.toImage()
        return [image.pixelColor(x, y).alpha() for y in range(32) for x in range(32)]

    frames = [frame.toImage() for frame in snowy["sleep"].right]
    assert frames[0] != dry["sleep"].right[0].toImage() and frames[0] != frames[1]
    for one, other in zip(dry["sleep"].right, snowy["sleep"].right):
        assert mask(one) == mask(other)  # значит, клики проходят так же
    assert dry["stand"].right[0].toImage() == snowy["stand"].right[0].toImage()


@pytest.mark.parametrize("item", [item for item in BALANCE.items if item.for_sale],
                         ids=lambda item: item.id)
def test_every_item_can_be_bought_and_worn(world, item):
    world.db.add_coins(item.price)
    world.game.buy(item)
    world.game.toggle(item)
    assert world.game.coins() == 0 and world.game.owned() == {item.id: True}
    look = world.game.look
    assert getattr(look, item.kind.value) == item.id
    world.restart()
    assert world.game.look == look


# --- интерфейс --------------------------------------------------------------


def test_achievement_box(world):
    world.study_days(3)
    box = AchievementBox(world.rewards)
    box.show()
    assert box.bars["streak_3"].format() == "Получено ✓"
    assert box.bars["streak_7"].format() == "3 / 7"
    assert box.bars["bosses_1"].format() == "0 / 1"
    world.day += timedelta(days=5)
    box.refresh()
    assert box.bars["streak_7"].format() == "0 / 7"  # серия прервалась
    assert box.bars["streak_3"].format() == "Получено ✓"
    box.close()

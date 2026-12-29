"""Сундук дня, серия, находки, задание дня и предел своих квестов."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import random
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fox.activity_service import ActivityService
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category
from fox.core.income import (
    BonusRule, ChestRule, FindRule, Finds, Source, TaskRule, factor_text, income_text,
)
from fox.core.pet import Motion, Pet, State
from fox.core.quests import Repeat
from fox.core.skills import Skill
from fox.core.species import load_species
from fox.core.surfaces import FLOOR_ID, Platform, Rect
from fox.core.tasks import MIN_TASKS, TASKS_PATH, TasksError, choose, load_tasks
from fox.core.tracker import Segment
from fox.daily_service import DailyService
from fox.focus_service import FocusService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.storage.database import Database
from fox.ui import coin as coin_module
from fox.ui.coin import CoinWindow
from fox.ui.pet_window import PetWindow

MONDAY = date(2026, 12, 21)
BALANCE = load_balance()
TASKS = load_tasks()
KINDS = load_species()


class World:
    def __init__(self, path, balance=BALANCE, tasks=TASKS):
        self.path, self.balance, self.tasks, self.day = path, balance, tasks, MONDAY
        self.chests, self.done = [], []
        self.open()

    def open(self):
        self.db = Database(self.path)
        today = lambda: self.day
        self.activity = ActivityService(self.db, self.balance, lambda _: None, lambda: 0, today)
        self.quests = QuestService(self.activity, self.db, self.balance, today)
        self.game = GameService(self.activity, self.quests, self.db, self.balance, today)
        self.focus = FocusService(self.activity, self.game, self.balance.focus)
        self.daily = DailyService(
            self.activity, self.quests, self.game, self.focus, self.db, self.balance, self.tasks,
            today, random.Random(5),
        )
        self.daily.chest_found.connect(lambda: self.chests.append(self.day))
        self.daily.task_done.connect(lambda task, coins: self.done.append((task.id, coins)))

    def restart(self):
        self.db.close()
        self.open()

    def spend(self, minutes, category=Category.STUDY, day=None):
        start = datetime.combine(day or self.day, datetime.min.time()).replace(hour=12)
        self.activity._save_segment(Segment("a.exe", category, start, start, minutes * 60))

    def income(self, source):
        return self.db.income(self.day).get(source, 0)


@pytest.fixture
def world(tmp_path):
    QApplication.instance() or QApplication([])
    made = []

    def make(tasks=TASKS, **rules):
        made.append(World(tmp_path / "fox.db", replace(BALANCE, **rules), tasks))
        return made[-1]

    yield make
    for item in made:
        item.db.close()


def only(goals):
    """Одно задание на все дни."""
    return tuple(replace(TASKS[0], id=f"t{i}", goals=goals) for i in range(MIN_TASKS))


# --- сундук -----------------------------------------------------------------


def test_chest_comes_once_a_day_and_waits(world):
    w = world()
    w.spend(29)
    assert w.daily.chests == 0 and w.daily.chest_state() == (29 * 60, 30 * 60, False)
    w.spend(1)
    w.spend(200)
    assert (w.daily.chests, len(w.chests)) == (1, 1) and w.income(Source.CHEST) == 0
    w.restart()
    w.day += timedelta(days=3)  # не сгорает
    assert w.daily.chests == 1
    w.spend(30)
    assert w.daily.chests == 2
    before = w.db.coins()
    coins = w.daily.open_chests()
    assert w.db.coins() == pytest.approx(before + coins)
    assert w.daily.open_chests() == 0 and w.daily.chests == 0
    w.restart()
    w.spend(30)
    assert w.daily.chests == 0  # открытый второй раз не выдаётся


def test_games_and_rest_bring_nothing(world):
    w = world()
    for category in (Category.GAMES, Category.REST):
        w.spend(600, category)
    assert w.db.coins() == 0 and w.daily.chests == 0 and not w.daily.finds.due


def test_moving_the_clock_does_not_pay_twice(world):
    w = world(tasks=only((("useful", 30),)))
    w.spend(40)
    w.daily.open_chests()
    coins = w.db.coins()
    for step in (1, -1, -1, 1, 5, -5):
        w.day += timedelta(days=step)
        w.activity.observed.emit(None)
        w.restart()
        w.daily.open_chests()
    assert w.db.coins() == coins and len(w.done) == 1


def test_time_after_midnight_counts_for_its_own_day(world):
    w = world()
    w.day += timedelta(days=1)
    w.spend(30, day=MONDAY)
    assert w.db.has_chest(MONDAY) and not w.db.has_chest(w.day)


def test_clearing_history_does_not_bring_a_second_chest(world):
    w = world()
    w.spend(30)
    w.daily.open_chests()
    w.db.clear_history(w.day)
    w.spend(30)
    assert w.daily.chests == 0


# --- серия ------------------------------------------------------------------


def test_streak_multiplies_some_sources(world):
    w = world(tasks=only((("useful", 20),)))
    w.day += timedelta(days=30)
    w.db.save_streak(replace(w.db.streak(w.day), count=5, last=w.day - timedelta(days=1)))
    w.restart()
    assert w.quests.factor() == 1.5
    w.spend(10)
    assert w.income(Source.USEFUL) == pytest.approx(BALANCE.earned_coins(Category.STUDY, 600) * 1.5)
    w.spend(10)
    assert w.income(Source.TASK) == BALANCE.task.coins  # задание без множителя
    w.spend(10)
    assert w.quests.factor() == 1.6
    assert w.game.complete_focus(BALANCE.focus) == pytest.approx(BALANCE.focus.coins * 1.6)


def test_factor_has_a_limit():
    rule = BonusRule(0.1, 2)
    assert [rule.factor(n) for n in (0, 1, 10, 400)] == [1, 1.1, 2, 2]
    assert [factor_text(n) for n in (1, 1.5, 2, 1.25)] == ["×1", "×1,5", "×2", "×1,25"]
    assert BonusRule(0, 2).factor(50) == 1


# --- находки ----------------------------------------------------------------


def test_finds_follow_useful_time_and_stop_at_the_limit(world):
    w = world(finds=FindRule(5, {"from": 2, "to": 2}, {"from": 10, "to": 10}, 60))
    w.spend(9)
    assert not w.daily.find_due()
    w.spend(1)
    assert w.daily.find_due()
    assert [w.daily.pick_find(2) for _ in range(4)] == [2, 2, 1, 0]
    assert w.income(Source.FIND) == 5 and not w.daily.find_due()
    w.restart()
    w.spend(60)
    assert not w.daily.find_due()
    w.day += timedelta(days=1)
    w.spend(20)
    assert w.daily.find_due()


# --- задание ----------------------------------------------------------------


def test_tasks_file_is_what_was_promised():
    assert len(TASKS) >= 15 and len({task.title for task in TASKS}) == len(TASKS)
    for task in TASKS:
        assert sum(n for name, n in task.goals if name in ("useful", "study", "creative", "order")) <= 60


def test_tasks_do_not_repeat_for_a_week(world):
    w = world()
    seen = []
    for _ in range(60):
        seen.append(w.daily.task()[0].id)
        assert seen[-1] not in seen[-8:-1]
        w.day += timedelta(days=1)
        w.activity.observed.emit(None)
    assert len(set(seen)) >= 15


def test_task_is_paid_once_and_kept(world):
    w = world(tasks=only((("useful", 20), ("breaks", 1))))
    first = w.daily.task()[0].id
    w.spend(20)
    w.restart()
    assert w.daily.task()[0].id == first and w.done == []
    for _ in range(2):
        w.db.add_break(w.day, Skill.HEALTH, 15, BALANCE)
        w.activity.progressed.emit(w.day)
    w.restart()
    w.spend(20)
    assert w.done == [(first, 12)] and w.income(Source.TASK) == 12
    assert w.daily.task()[2:] == (True, False) and not w.daily.replace_task()


def test_task_is_replaced_once_a_day(world):
    w = world()
    first = w.daily.task()[0].id
    assert w.daily.replace_task()
    second = w.daily.task()[0].id
    w.restart()
    assert first != second == w.daily.task()[0].id
    assert not w.daily.replace_task()
    w.day += timedelta(days=1)
    assert w.daily.task()[0].id not in (first, second) and w.daily.replace_task()


def test_removed_task_gets_a_substitute(world):
    w = world()
    gone = w.daily.task()[0].id
    w.tasks = tuple(task for task in TASKS if task.id != gone)
    w.restart()
    assert w.daily.task()[0].id != gone


def test_impossible_or_ready_tasks_are_not_given():
    ready = {"useful": 3600, "study": 3600}
    for _ in range(100):
        task = choose(TASKS, [], ready, {"chest", "finds"})
        assert not task.done(ready) and not {"chest", "finds"} & {name for name, _ in task.goals}


@pytest.mark.parametrize("old, new", [
    ('id = "useful_50"', 'id = "useful_40"'), ("useful = 40", "usefull = 40"),
    ("useful = 40", "useful = -1"), ("useful = 40", 'useful = "много"'), ("[[tasks]]", "[[tasks"),
    ("goals = { useful = 40 }", ""),
])
def test_mistakes_in_tasks_are_explained(tmp_path, old, new):
    text = TASKS_PATH.read_text(encoding="utf-8")
    assert old in text
    (tmp_path / "tasks.toml").write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(TasksError):
        load_tasks(tmp_path / "tasks.toml")


# --- свои квесты, выключатели, база ------------------------------------------


def test_own_quests_are_limited_per_day(world):
    w = world()
    for number in range(30):
        w.quests.add_custom(f"Дело {number}", Repeat.ONCE, Skill.INTELLECT)
        w.quests.complete_manual(w.quests.states()[-1].quest)
    assert w.income(Source.CUSTOM) == BALANCE.custom_coins == 10
    assert w.activity.hero.experience[Skill.INTELLECT] == 20 * BALANCE.custom_rewarded
    w.day += timedelta(days=1)
    w.quests.add_custom("Завтра", Repeat.ONCE, Skill.INTELLECT)
    w.quests.complete_manual(w.quests.states()[-1].quest)
    assert w.income(Source.CUSTOM) == 5


def test_everything_can_be_switched_off(world, tmp_path):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    for old, new in (
        ("per_day = 0.1", "per_day = 0"), ("minutes = 30                   #", "minutes = 0 #"),
        ("coins_per_day = 6 ", "coins_per_day = 0 "), ("coins = 12 ", "coins = 0 "),
        ("enabled = 1", "enabled = 0"),
    ):
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    (tmp_path / "balance.toml").write_text(text, encoding="utf-8")
    off = load_balance(tmp_path / "balance.toml")
    assert not off.trips_enabled
    w = world(bonus=off.bonus, chest=off.chest, finds=off.finds, task=off.task)
    w.spend(300)
    assert w.daily.chests == 0 and w.daily.task() is None and not w.daily.find_due()
    assert w.quests.factor() == 1
    assert set(w.db.income(w.day)) <= {Source.USEFUL, Source.QUEST, Source.LEVEL, Source.ACHIEVEMENT}


@pytest.mark.parametrize("old, new", [
    ("maximum = 2", "maximum = 0.5"), ("from = 5, to = 11", "from = 12, to = 11"), ("[chest]", "[chests]"),
    ("from = 10, to = 18", "from = 10"),
])
def test_mistakes_in_balance_are_explained(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    (tmp_path / "balance.toml").write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BalanceError):
        load_balance(tmp_path / "balance.toml")


def test_income_adds_up(world):
    w = world()
    for _ in range(4):
        w.spend(90)
        w.daily.open_chests()
        w.day += timedelta(days=1)
    total = sum(sum(w.db.income(MONDAY + timedelta(days=n)).values()) for n in range(5))
    assert w.db.coins() == pytest.approx(total)
    assert income_text({}) == "Сегодня монет ещё не было"
    assert income_text({Source.CHEST: 22.0, Source.TRIP: 4, Source.FIND: 0.2}) == (
        "Сегодня 26 монет: сундук 22, поход 4")


# --- питомец и монетка --------------------------------------------------------


@pytest.fixture(params=KINDS, ids=lambda kind: kind.id)
def pet(request):
    pet = Pet(900, 1032, request.param.motion, random.Random(2))
    pet.set_platforms([Platform(FLOOR_ID, 0, 1920, 1032)])
    pet.update(0.01)
    return pet


def play(pet, seconds):
    seen = [pet.state]
    for _ in range(round(seconds * 30)):
        pet.update(1 / 30)
        if pet.state is not seen[-1]:
            seen.append(pet.state)
    return seen


def test_digs_up_a_coin(pet):
    assert pet.amuse(State.FIND, 48) and not pet.found
    while pet.state is not State.FIND:
        pet.update(1 / 30)
    while pet.state is State.FIND:
        assert not pet.found
        pet.update(1 / 30)
    assert pet.found


def test_interrupted_digging_finds_nothing(pet):
    pet.amuse(State.FIND, 48)
    pet.update(1)
    pet.calm()
    play(pet, 6)
    assert not pet.found


def test_brings_the_chest_and_opens_it(pet):
    pet.offer_chest()
    assert pet.state is State.CHEST and pet.motion is Motion.GROUND
    pet.open_chest()
    assert pet.state is State.TREASURE
    assert State.STAND in play(pet, 5)
    pet.force(State.STUDY)
    assert not pet.offer_chest() and pet.offer_chest(may_leave_book=True)
    assert play(pet, 60)[:2] == [State.CHEST, State.STUDY]


@pytest.fixture
def coin(monkeypatch):
    app = QApplication.instance() or QApplication([])
    pet = Pet(900, 1032, KINDS[0].motion, random.Random(2))
    pet.set_platforms([Platform(FLOOR_ID, 0, 1920, 1032)])
    pet.update(0.01)
    window = PetWindow(pet, "FoxPet")
    clock = [100.0]
    cursor = [(100, 100)]
    monkeypatch.setattr(coin_module.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(coin_module.desktop, "visible_cursor", lambda: cursor[0])
    monkeypatch.setattr(coin_module.desktop, "move_window", lambda *_: None)
    monkeypatch.setattr(coin_module.desktop, "window_rect", lambda _: Rect(0, 0, 24, 24))
    monkeypatch.setattr(window, "pixels", lambda: 96)
    monkeypatch.setattr(window, "isVisible", lambda: True)
    result = CoinWindow(window, 60)
    result.clock, result.cursor = clock, cursor
    result.got, result.lost = [], []
    result.picked.connect(result.got.append)
    result.missed.connect(result.lost.append)
    yield result
    result.close()


def press(widget, button=Qt.MouseButton.LeftButton):
    widget.mousePressEvent(QMouseEvent(
        QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5), button, button,
        Qt.KeyboardModifier.NoModifier))


def test_coin_is_taken_once(coin):
    coin.drop(3)
    assert coin.isVisible() and coin.waiting
    assert coin.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    press(coin, Qt.MouseButton.RightButton)
    press(coin)
    press(coin)
    assert coin.got == [3] and not coin.isVisible() and coin.lost == []


def test_coin_disappears_after_a_minute(coin):
    coin.drop(3)
    coin.clock[0] += 59
    coin.check()
    assert coin.isVisible()
    coin.clock[0] += 2
    coin.check()
    assert not coin.isVisible() and coin.lost == [False] and coin.got == []


def test_coin_does_not_fall_under_the_cursor(coin):
    pet = coin._pet_window.pet
    size = coin._pet_window.pixels()
    coin.cursor[0] = round(pet.x + pet.facing * coin_module.ASIDE * size), round(pet.y - 5)
    coin.drop(3)
    assert not coin.isVisible() and coin.waiting
    coin.cursor[0] = (100, 100)
    coin.check()
    assert coin.isVisible()


def test_coin_goes_with_its_window(coin):
    coin.drop(3)
    coin._pet_window.pet.platforms = []
    coin.check()
    assert not coin.isVisible() and coin.lost == [True]

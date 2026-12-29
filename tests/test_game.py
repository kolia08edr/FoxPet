"""Боссы, монеты, вещи и эволюция."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sqlite3
from datetime import datetime

import pytest
from PySide6.QtWidgets import QApplication

from fox.activity_service import ActivityService
from fox.core.balance import load_balance
from fox.core.bosses import Boss, strike
from fox.core.categories import Category
from fox.core.items import Evolution, ItemKind, Look
from fox.core.skills import Skill
from fox.core.text import format_coins
from fox.core.tracker import Segment
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.storage.database import MIGRATIONS, Database
from fox.ui.boss_box import BossBox
from fox.ui.inventory_tab import InventoryTab
from fox.ui.sprites import load_animations, load_item

STUDY, ORDER = Category.STUDY, Category.ORDER


# --- логика ---------------------------------------------------------------


def test_strike_hits_first_living_boss_and_passes_the_rest():
    bosses = [
        Boss(1, "a", STUDY, 100, 100, True), Boss(2, "b", ORDER, 100),
        Boss(3, "c", STUDY, 100, 40), Boss(4, "d", STUDY, 100),
    ]
    first, second = strike(bosses, STUDY, 90)
    assert (first.id, first.damage, first.defeated) == (3, 100, True)
    assert (second.id, second.damage, second.defeated) == (4, 30, False)


def test_strike_without_targets():
    assert strike([Boss(1, "a", ORDER, 100)], STUDY, 50) == []


def test_many_small_strikes_kill():
    boss = Boss(1, "a", STUDY, 100)
    for _ in range(1200):
        boss = (strike([boss], STUDY, 100 / 1200) or [boss])[0]
    assert boss.defeated


@pytest.mark.parametrize("level, skill, form", [
    (4, Skill.ORDER, ""), (5, None, ""), (5, Skill.ORDER, "order_2"),
    (11, Skill.INTELLECT, "intellect_2"), (12, Skill.HEALTH, "health_3"),
])
def test_evolution(level, skill, form):
    assert Evolution(5, 12).form(level, skill) == form


def test_format_coins():
    assert [format_coins(n) for n in (0, 1, 4, 25)] == ["0 монет", "1 монета", "4 монеты", "25 монет"]


# --- картинки ---------------------------------------------------------------


@pytest.fixture(scope="module")
def qt():
    yield QApplication.instance() or QApplication([])


def test_every_form_has_all_animations(qt):
    forms = [""] + [f"{skill.value}_{stage}" for skill in Skill for stage in (2, 3)]
    counts = {
        tuple((state, len(a.right)) for state, a in load_animations(32, Look(form)).items())
        for form in forms
    }
    assert len(counts) == 1


def test_every_item_has_a_picture(qt):
    for item in load_balance().items:
        assert load_item(item.id).width() == 32


def test_clothes_change_the_picture_and_house_only_in_sleep(qt):
    plain, dressed = load_animations(32), load_animations(32, Look("", "crown", "scarf", None))
    housed = load_animations(32, Look("", None, None, "castle"))

    def same(one, other, state):
        return one[state].right[0].toImage() == other[state].right[0].toImage()

    assert not any(same(plain, dressed, state) for state in plain)
    assert [state for state in plain if not same(plain, housed, state)] == ["sleep", "grumble"]


# --- служба и база ----------------------------------------------------------


class World:
    def __init__(self):
        self.db = Database(":memory:")
        self.balance = load_balance()
        self.activity = ActivityService(self.db, self.balance, lambda _: None, lambda: 0)
        self.quests = QuestService(self.activity, self.db, self.balance)
        self.game = GameService(self.activity, self.quests, self.db, self.balance)
        self.victories, self.looks = [], []
        self.activity.boss_defeated.connect(self.victories.append)
        self.game.look_changed.connect(self.looks.append)

    def spend(self, minutes, category=STUDY):
        now = datetime.now()
        self.activity._save_segment(Segment("a.exe", category, now, now, minutes * 60))

    def item(self, id):
        return next(item for item in self.game.items if item.id == id)


@pytest.fixture
def world(qt):
    world = World()
    yield world
    world.db.close()


def test_coins_for_time_quest_and_level(world):
    world.spend(30, Category.GAMES)
    assert world.game.coins() == 0
    world.spend(60)
    # 10 за час, 5 за дневной квест (и ещё десятая часть за первый день серии), 20 за второй уровень
    assert world.db.coins() == pytest.approx(35.5)


def test_boss_fight(world):
    world.game.add_boss("Экзамен", STUDY, 2)
    world.spend(90)
    boss = world.game.bosses()[0]
    assert (boss.health, boss.left) == (200, pytest.approx(50)) and world.victories == []
    world.spend(60, ORDER)
    assert world.game.bosses()[0].left == pytest.approx(50)
    coins = world.db.coins()
    world.spend(30)
    victory, = world.victories
    assert victory.item_title == "Корона" and world.game.owned() == {"crown": False}
    assert world.db.coins() >= coins + 100
    world.spend(30)
    assert len(world.victories) == 1


def test_bosses_give_different_items_then_only_coins(world):
    rare = [item.title for item in world.game.items if item.rare]
    for number in range(len(rare) + 1):
        world.game.add_boss(str(number), STUDY, 1)
    world.spend(60 * (len(rare) + 1))
    assert [v.item_title for v in world.victories] == rare + [None]


def test_buying(world):
    beanie, crown = world.item("beanie"), world.item("crown")
    world.game.buy(beanie)
    assert world.game.owned() == {}
    world.db.add_coins(100)
    world.game.buy(beanie)
    world.game.buy(beanie)
    world.game.buy(crown)
    assert world.game.owned() == {"beanie": False} and world.game.coins() == 60


def test_wearing_replaces_same_kind_only(world):
    world.db.add_coins(1000)
    for id in ("beanie", "top_hat", "scarf"):
        world.game.buy(world.item(id))
        world.game.toggle(world.item(id))
    assert world.game.look == Look("", "top_hat", "scarf", None)
    world.game.toggle(world.item("top_hat"))
    assert world.looks[-1] == Look("", None, "scarf", None)


def test_look_evolves_with_level(world):
    world.spend(60 * 8)
    assert world.activity.hero.level.number >= 5
    assert world.looks == [Look("intellect_2")]


def test_removed_item_in_balance_does_not_break_look(world):
    world.db._db.execute("INSERT INTO inventory VALUES ('old_hat', 'hat', 1)")
    assert world.game._current_look() == Look()


def test_progress_survives_history_deletion(world):
    world.db.add_coins(100)
    world.game.buy(world.item("scarf"))
    world.game.add_boss("Экзамен", STUDY, 2)
    world.spend(60)
    coins = world.db.coins()
    world.activity.clear_history()
    assert world.db.coins() == coins and "scarf" in world.game.owned()
    assert world.game.bosses()[0].left == pytest.approx(100)


def test_stage_four_database_is_upgraded(tmp_path):
    path = tmp_path / "fox.db"
    old = sqlite3.connect(path)
    old.executescript("".join(MIGRATIONS[:3]) + "PRAGMA user_version = 3;")
    old.execute("INSERT INTO skills VALUES ('order', 70)")
    old.commit()
    old.close()
    db = Database(path)
    assert (db.coins(), db.bosses(), db.inventory()) == (0, [], {})
    assert db.experience() == {Skill.ORDER: 70}
    db.close()


# --- вкладки ----------------------------------------------------------------


def test_inventory_tab(world):
    world.db.add_coins(45)
    tab = InventoryTab(world.game)
    tab.show()
    assert tab.coins_label.text() == "45 монет"
    assert tab.buttons["beanie"].isEnabled() and not tab.buttons["top_hat"].isEnabled()
    assert not tab.buttons["crown"].isEnabled()
    tab.buttons["beanie"].click()
    assert tab.buttons["beanie"].text() == "Использовать"
    assert not tab.buttons["scarf"].isEnabled()  # монет больше не хватает
    tab.buttons["beanie"].click()
    assert tab.buttons["beanie"].text() == "Убрать" and world.game.look.hat == "beanie"
    assert {item.kind for item in world.game.items} == set(ItemKind)
    tab.close()


def test_boss_box(world, monkeypatch):
    box = BossBox(world.game)
    box.show()
    box.title_edit.setText("Экзамен")
    box.hours_spin.setValue(2)
    box.add_button.click()
    world.spend(30)
    assert box.bars[1].format() == "150 / 200 (ещё 1,5 ч)"
    monkeypatch.setattr(box, "_confirm", lambda boss: False)
    box.remove_buttons[1].click()
    assert world.game.bosses()
    world.spend(90)
    assert box.bars[1].format() == "Побеждён ✓ Награда: Корона"
    box.remove_buttons[1].click()
    assert world.game.bosses() == [] and "crown" in world.game.owned()
    box.close()

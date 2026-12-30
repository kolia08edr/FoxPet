"""Походы: время, добыча ровно один раз, истории, уход и возвращение."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import random
import sqlite3
from collections import Counter
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

import fox.app
from fox.app import FoxApp
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category
from fox.core.income import Source
from fox.core.pet import Motion, State
from fox.core.phrases import load_phrases
from fox.core.screens import ScreenWatch
from fox.core.species import load_species
from fox.core.surfaces import Monitor, Rect, WindowInfo
from fox.core.tracker import Observation, Segment, Status
from fox.core.trips import (
    COMMON, RECENT, TRIPS_PATH, Length, Trip, TripsError, TripState, left_text, load_trips, plan_trip,
)
from fox.storage.database import MIGRATIONS, Database
from fox.ui import pet_window
from fox.ui.sprites import load_souvenir

BALANCE = load_balance()
TEXTS = load_trips()
KINDS = load_species()
NOON = datetime(2026, 12, 29, 12)
MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
GAME = WindowInfo(1, MAIN.bounds, has_caption=False)
VIDEO = WindowInfo(2, LEFT.bounds, has_caption=False)


def useful(minutes, category=Category.STUDY, start=NOON):
    return Segment("a.exe", category, start, start + timedelta(minutes=minutes), minutes * 60)


# --- тексты и числа ---------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_every_kind_has_its_own_stories(kind):
    stories = TEXTS.of(kind)
    assert len(set(stories)) >= 12
    others = {text for other in KINDS if other is not kind for text in TEXTS.of(other)}
    assert not others & set(stories)


def test_a_kind_without_stories_uses_the_common_ones():
    owl = SimpleNamespace(id="owl", agree=KINDS[2].agree)
    assert len(TEXTS.of(owl)) >= 3 and not any("|" in text for text in TEXTS.of(owl))


def test_wrong_cursor_distance_is_explained(tmp_path):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    path = tmp_path / "balance.toml"
    assert "[cursor]\ndistance = 5" in text
    path.write_text(text.replace("[cursor]\ndistance = 5", "[cursor]\ndistance = -5"), encoding="utf-8")
    with pytest.raises(BalanceError, match="не меньше нуля"):
        load_balance(path)


def test_every_souvenir_is_drawn():
    QApplication.instance() or QApplication([])
    assert 8 <= len(TEXTS.souvenirs) <= 10
    assert all(not load_souvenir(item.id).isNull() for item in TEXTS.souvenirs)


@pytest.mark.parametrize("old, new, message", [
    ("[common]", "[owl]", "common"), ('id = "cone"', 'id = "coin"', "одинаковый id"),
    ('title = "Компас"\n', "", "title"), ("[fox]\nstories = [", "[fox]\nstories = 5\nx = [", "fox"),
    ("Рыл ямку", "Рыл " + "ы" * 200, "длиннее"), ("[cat]", "[cat", "TOML|строк|line"),
])
def test_mistakes_in_texts_are_explained(tmp_path, old, new, message):
    text = TRIPS_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "trips.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(TripsError, match=message):
        load_trips(path)


@pytest.mark.parametrize("old, new", [
    ("souvenir_chance = 0.35", "souvenir_chance = 35"), ("minutes = 120", "minutes = 0"),
    ("[trips.long]", "[trips.huge]"), ("coins = 16", ""),
])
def test_mistakes_in_numbers(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BalanceError):
        load_balance(path)


def test_stories_do_not_repeat_soon_and_new_souvenirs_come_first():
    rng, recent, owned = random.Random(2), [], Counter()
    stories = TEXTS.of(KINDS[0])
    for _ in range(300):
        trip = plan_trip(Length.LONG, BALANCE.trips[Length.LONG], stories, TEXTS.souvenirs,
                         recent, owned, rng)
        assert trip.story not in recent[:RECENT]
        recent.insert(0, trip.story)
        if trip.souvenir:
            assert trip.souvenir not in owned or len(owned) == len(TEXTS.souvenirs)
            owned[trip.souvenir] += 1
    assert set(recent) == set(stories) and len(owned) == len(TEXTS.souvenirs)
    assert 240 < sum(owned.values()) < 295  # примерно 0,9


def test_left_time_is_short():
    texts = [left_text(seconds) for seconds in (5, 600, 3600, 5400)]
    assert texts == ["1 мин", "10 мин", "1 ч", "1 ч 30 мин"]


def test_places_change_on_the_way():
    trip = [Trip(Length.SHORT, 100, 5, "", done=done).place for done in range(0, 101, 5)]
    assert len(set(trip)) == 5 and trip[-1] == "уже на пути домой"


# --- база -------------------------------------------------------------------


@pytest.fixture
def path(tmp_path):
    return tmp_path / "fox.db"


def start(db, minutes=30, coins=15, souvenir="cone"):
    return db.start_trip(Trip(Length.SHORT, minutes * 60, coins, "Был в лесу.", souvenir))


def add(db, segment):
    db.save_segment(segment)
    db.reward_activity(BALANCE)


def test_only_useful_time_moves_the_trip(path):
    db = Database(path)
    add(db, useful(60))  # до похода
    assert start(db) and not start(db)
    for category in (Category.GAMES, Category.REST, Category.OTHER):
        add(db, useful(60, category))
    assert db.trip().done == 0
    for category in (Category.STUDY, Category.CREATIVE, Category.ORDER):
        add(db, useful(5, category))
    assert db.trip().done == 15 * 60 and db.trip().state is TripState.AWAY
    db.close()
    db = Database(path)  # не сгорает
    assert db.trip().left == 15 * 60
    db.clear_history(NOON.date())
    assert db.trip().done == 15 * 60
    db.close()


def test_loot_is_given_exactly_once(path):
    db = Database(path)
    start(db)
    segment = useful(29)
    add(db, segment)
    before = db.coins()
    assert db.souvenirs() == {}
    segment.seconds = 31 * 60
    add(db, segment)
    assert db.coins() == pytest.approx(before + 15 + 10 * 2 / 60)
    for _ in range(3):  # закрытие, сон, обновление
        db.close()
        db = Database(path)
        db.reward_activity(BALANCE)
    assert db.trip().state is TripState.BACK and db.souvenirs() == {"cone": 1}
    assert db.coins() == pytest.approx(before + 15 + 10 * 2 / 60)
    db.save_told(db.trip())
    assert db.trip().state is TripState.TOLD
    start(db)
    add(db, useful(30))
    assert db.souvenirs() == {"cone": 2}
    db.close()


def test_failure_gives_nothing_and_loses_nothing(path, monkeypatch):
    db = Database(path)
    start(db)
    db.save_segment(useful(40))
    with monkeypatch.context() as broken:
        broken.setattr(db, "_advance_trip", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            db.reward_activity(BALANCE)
    assert db.coins() == 0 and db.trip().done == 0
    db.reward_activity(BALANCE)
    assert db.trip().state is TripState.BACK
    db.close()


def test_recalled_trip_leaves_nothing(path):
    db = Database(path)
    start(db)
    add(db, useful(29))
    coins = db.coins()
    assert db.cancel_trip() and not db.cancel_trip()
    add(db, useful(60))
    assert db.trip() is None and db.souvenirs() == {}
    level = db.income(date.today())[Source.LEVEL]  # заодно вырос
    assert db.coins() - level == pytest.approx(coins + 10)
    db.close()


def test_old_database_keeps_everything(path):
    old = sqlite3.connect(path)
    for script in MIGRATIONS[:6]:
        old.executescript(script)
    old.executescript(
        "PRAGMA user_version = 6; UPDATE wallet SET coins = 321.5;"
        "INSERT INTO skills VALUES ('order', 77); INSERT INTO inventory VALUES ('igloo', 'house', 1);"
        "INSERT INTO settings VALUES ('species', '\"cat\"');"
    )
    old.commit()
    old.close()
    db = Database(path)
    assert (db.coins(), db.inventory(), db.species()) == (321.5, {"igloo": True}, "cat")
    assert [*db.experience().values()] == [77] and db.trip() is None and db.souvenirs() == {}
    db.close()


def test_species_cannot_change_on_the_way(path):
    db = Database(path)
    db.add_coins(5000)
    start(db)
    assert not db.change_species("cat", 1000) and db.coins() == 5000
    db.cancel_trip()
    assert db.change_species("cat", 1000)
    db.close()


# --- край экрана ------------------------------------------------------------


def door(monitors, windows, x):
    watch = ScreenWatch()
    watch.update(monitors, windows, x, 1032, 0)
    return watch.update(monitors, windows, x, 1032, 2).door(x, 96)


def test_leaves_over_the_outer_edge():
    right = Monitor(Rect(1920, 0, 3840, 1080), Rect(1920, 0, 3840, 1032), "right")
    alone = door([MAIN], [], 300)
    assert (alone.side, alone.outside, alone.inside) == (-1, -48, 192)
    assert door([MAIN, LEFT], [], 300).side == 1  # слева другой монитор
    assert door([MAIN, LEFT, right], [], 300).bounds == MAIN.bounds
    beside = door([MAIN, LEFT, right], [VIDEO], 300)
    assert (beside.side, beside.outside) == (1, 1968)
    closed = door([MAIN, LEFT, right], [VIDEO, WindowInfo(3, right.bounds, has_caption=False)], 300)
    assert 48 <= closed.outside <= 1872  # над играми не проходит
    assert door([MAIN, LEFT], [GAME], 300).bounds == LEFT.bounds
    assert door([MAIN], [GAME], 300) is None


# --- вся программа ----------------------------------------------------------


@pytest.fixture
def world(monkeypatch, tmp_path):
    qt = QApplication.instance() or QApplication([])
    world = SimpleNamespace(now=100.0, monitors=[MAIN], windows=[], places={}, sent=[], played=[],
                            app=None, idle=0)

    def window_rect(hwnd):
        left, top = world.places.get(hwnd, (0, 0))
        return Rect(left, top, left + 96, top + 96)

    fake = pet_window.desktop
    monkeypatch.setattr(fake, "monitors", lambda: world.monitors)
    monkeypatch.setattr(fake, "windows", lambda: world.windows)
    monkeypatch.setattr(fake, "visible_cursor", lambda: None)
    monkeypatch.setattr(fake, "window_rect", window_rect)
    monkeypatch.setattr(fake, "work_area", lambda x, y: MAIN.work)
    monkeypatch.setattr(
        fake, "move_window", lambda hwnd, x, y: world.places.__setitem__(hwnd, (x, y))
    )
    monkeypatch.setattr(pet_window, "time", SimpleNamespace(monotonic=lambda: world.now))
    monkeypatch.setattr("fox.app.sound.play", world.played.append)
    monkeypatch.setattr("fox.activity_service.current_sample", lambda _: None)
    monkeypatch.setattr("fox.activity_service.idle_seconds", lambda: world.idle)
    phrases = {kind.id: load_phrases(species=kind, kinds=KINDS) for kind in KINDS}

    def launch():
        app = world.app = FoxApp(qt, tmp_path, BALANCE, KINDS, phrases)
        monkeypatch.setattr(app.tray, "showMessage", lambda *args: world.sent.append(args[1]))
        app.service._sample = lambda _: None
        app.service._idle = lambda: world.idle
        app.rewards._news = []
        app.pet_window.start()
        if app.trips.story_waits:
            app.pet_window.come_back()
        return app

    def wait(seconds):
        for tick in range(round(seconds * 20)):
            world.now += 0.05
            if world.app.pet_window.isVisible():
                world.app.pet_window._tick()
            if tick % 10 == 0:
                world.app.pet_window.scan()
        world.app.service.observed.emit(Observation(Status.SKIPPED))

    def work(minutes, category=Category.STUDY):
        world.app.service._save_segment(useful(minutes, category))

    def restart():
        world.app.close()
        world.app.pet_window.close()
        return launch()

    world.launch, world.wait, world.work, world.restart = launch, wait, work, restart
    launch()
    wait(1)
    world.app.bubble.clear_all()
    world.sent.clear()
    yield world
    world.app.close()
    world.app.pet_window.close()
    qt.aboutToQuit.disconnect()


def test_from_departure_to_the_story(world):
    app = world.app
    app.trips.start(Length.SHORT)
    assert app.pet.state is State.HIKE and app.pet_window.isVisible()
    world.wait(20)
    assert app.pet_window.away and not app.pet_window.isVisible()
    assert app.tray.recall_action.isVisible() and "в походе" in app.tray.toolTip()
    world.work(29)
    world.wait(2)
    assert not app.pet_window.isVisible()
    coins = app.game.coins()
    world.work(2)
    assert app.pet_window.isVisible() and app.pet.state is State.HIKE
    world.wait(1)
    assert app.trips.story_waits  # сначала входит
    world.wait(6)
    assert app.trips.trip.state is TripState.TOLD and app.pet_window.at_home
    queue = [app.bubble._current, *app.bubble._queue]
    assert any("Добыча: 4 монеты" in text for text in queue)
    assert app.game.coins() >= coins + 4 and MAIN.bounds.left < app.pet.x < MAIN.bounds.right


def test_window_shows_the_way_and_asks_before_recall(world, monkeypatch):
    app = world.app
    box = app.main_window.hero_tab.trip_box
    box.choices[Length.MEDIUM].trigger()
    world.wait(20)
    world.work(20)
    assert "на лесной тропинке" in box.text_label.text() and box.left_label.text() == "40 мин"
    answers, asked = ["Пусть идёт", "Позвать домой"], []

    def answer(dialog):
        asked.append(dialog.informativeText())
        next(b for b in dialog.buttons() if b.text() == answers[len(asked) - 1]).click()

    monkeypatch.setattr(QMessageBox, "exec", answer)
    box.recall_button.click()
    assert app.trips.away and "без добычи" in asked[0]
    coins = app.game.coins()
    box.recall_button.click()
    assert not app.trips.away and app.trips.trip is None and app.pet_window.isVisible()
    assert app.game.coins() == coins and box.recall_button.isHidden()


def test_shop_explains_why_he_cannot_be_changed(world):
    app = world.app
    app.database.add_coins(5000)
    tab = app.main_window.inventory_tab
    monkey = tab.isVisible
    tab.isVisible = lambda: True
    app.trips.start(Length.SHORT)
    assert "в походе" in tab.species_hint.text()
    assert not any(button.isEnabled() for button in tab.species_buttons.values())
    app.trips.recall()
    assert all(button.isEnabled() for button in tab.species_buttons.values())
    tab.isVisible = monkey


def test_messages_come_from_the_tray(world):
    app = world.app
    app.trips.start(Length.LONG)
    world.wait(20)
    world.played.clear()
    app._celebrate("Новый уровень: 9!", "level")
    app._remind("Пора отдохнуть")
    assert world.sent == ["Новый уровень: 9!", "Пора отдохнуть"]
    assert world.played == ["level", "reminder"] and not app.bubble.isVisible()
    world.windows = [GAME]
    app._celebrate("Квест", "quest")
    assert len(world.sent) == 2 and len(world.played) == 2  # поверх игры ничего
    world.wait(1)
    assert len(world.sent) == 2
    world.windows = []
    world.wait(1)
    assert world.sent[-1] == "Квест"


def test_unsaid_messages_are_passed_to_the_tray(world):
    app = world.app
    app.trips.start(Length.SHORT)
    app.bubble.say("первое")
    app.bubble.say("второе")
    world.wait(20)
    assert "второе" in world.sent[-1] and not app.bubble.isVisible()


def test_return_waits_for_the_end_of_the_game(world):
    app = world.app
    app.trips.start(Length.SHORT)
    world.wait(20)
    world.windows = [GAME]
    world.wait(3)
    world.work(30)
    world.wait(5)
    assert app.pet_window.away and app.trips.story_waits
    world.windows = []
    world.wait(8)
    assert app.pet_window.isVisible() and not app.trips.story_waits


def test_returns_to_the_free_monitor(world):
    app = world.app
    world.monitors = [MAIN, LEFT]
    app.trips.start(Length.SHORT)
    world.wait(25)
    world.windows = [GAME]
    world.wait(3)
    world.work(30)
    world.wait(8)
    assert app.pet_window.isVisible() and app.pet.x <= -48


def test_quiet_return_in_focus_session(world):
    app = world.app
    app.trips.start(Length.SHORT)
    world.wait(20)
    app.focus.start()
    world.played.clear()
    world.work(31)
    world.wait(8)
    assert app.pet.state is State.STUDY and app.pet_window.at_home
    assert app.trips.story_waits and "Добыча" not in app.bubble.text()
    app.focus.stop()
    world.wait(1)
    assert not app.trips.story_waits


@pytest.mark.parametrize("finished", [False, True])
def test_restart_during_the_trip(world, finished):
    world.app.trips.start(Length.SHORT)
    world.wait(20)
    world.work(20)
    if finished:  # дошёл, но рассказать не успел
        world.app.focus.start()
        world.work(20)
    coins = world.app.game.coins()
    app = world.restart()
    assert app.game.coins() == coins
    if finished:
        assert app.pet.state is State.HIKE
        world.wait(8)
        assert not app.trips.story_waits and app.game.coins() == coins
    else:
        assert app.pet_window.away and not app.pet_window.isVisible()
        assert app.trips.trip.left == pytest.approx(600)


def test_hidden_pet_goes_and_returns_unseen(world):
    app = world.app
    app.pet_window.set_hidden_by_user(True)
    app.trips.start(Length.SHORT)
    assert app.pet_window.away
    world.work(30)
    world.wait(2)
    assert not app.pet_window.isVisible() and "Добыча" in world.sent[-1]
    app.pet_window.set_hidden_by_user(False)
    world.wait(1)
    assert app.pet_window.isVisible() and 0 < app.pet.x < 1920


def test_can_be_called_back_before_he_left(world):
    app = world.app
    app.trips.start(Length.SHORT)
    world.wait(1)
    app.trips.recall()
    world.wait(25)
    assert app.pet_window.isVisible() and not app.pet.leaving and app.pet.state is not State.HIKE


def test_taken_in_the_hand_he_still_goes(world):
    app = world.app
    app.trips.start(Length.SHORT)
    world.wait(1)
    app.pet.grab()
    app.pet.drag_to(900, 400)
    app.pet.release()
    world.wait(25)
    assert app.pet_window.away


def test_goes_from_the_top_of_a_window(world):
    app = world.app
    world.windows = [WindowInfo(5, Rect(500, 500, 1300, 900))]
    world.wait(2)
    world.app.pet.motion, world.app.pet.x, world.app.pet.y = Motion.FALL, 900.0, 450.0
    world.wait(2)
    assert app.pet.platform.id == 5
    app.trips.start(Length.SHORT)
    world.wait(30)
    assert app.pet_window.away

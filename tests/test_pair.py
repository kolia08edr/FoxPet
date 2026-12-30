"""Второй питомец: поведение вдвоём, цена, роли, сообщения и монеты."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import random
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from fox.app import FoxApp
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category
from fox.core.pair import CHASE, GREET, NAP, Pair, PairRule
from fox.core.pet import Motion, Pet, State
from fox.core.phrases import load_phrases
from fox.core.species import load_species
from fox.core.surfaces import Monitor, Platform, Rect, WindowInfo
from fox.core.tracker import Observation, Segment, Status
from fox.core.trips import Length
from fox.game_service import MAIN, SECOND
from fox.storage.database import Database
from fox.ui import pet_window
from fox.ui.pet_window import PetWindow

BALANCE = load_balance()
KINDS = load_species()
FOX, CAT, PANDA = KINDS
SIZE = 96
FLOOR = Platform(0, 0, 1920, 1032)
SCREEN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
SIDE = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
AWAKE = {State.WALK} | {State.TAIL, State.DIG, State.BUTTERFLY}


def couple(seed=1, floor=FLOOR, places=(700, 1100), kinds=(FOX, CAT)):
    pets = []
    for index, (x, kind) in enumerate(zip(places, kinds)):
        pet = Pet(x, floor.y - 1, kind.motion, random.Random(seed * 10 + index))
        pet.set_platforms([floor])
        pets.append(pet)
    return pets


def live(pets, pair, seconds, step=0.05, each=None, kinds=("fox", "cat"), start=0.0, **state):
    """Проживает время. Возвращает, сколько секунд питомцы стояли друг на друге."""
    overlap = 0.0
    for tick in range(round(seconds / step)):
        now = start + tick * step
        if tick % 10 == 0:
            pair.step(now, pets, kinds, SIZE, **state)
        for pet in pets:
            pet.update(step)
        still = not any(pet.moving for pet in pets)
        overlap += step * (still and abs(pets[0].x - pets[1].x) < SIZE * 0.9)
        if each:
            each(now)
    return overlap


@pytest.mark.parametrize("seed", range(6))
def test_only_one_walks_and_they_never_stand_on_each_other(seed):
    pets, pair = couple(seed), Pair(BALANCE.pair, random.Random(seed))
    walked = [0, 0]

    def look(now):
        walking = [pet.state is State.WALK for pet in pets]
        for index in (0, 1):
            walked[index] += walking[index]
        if pair.meeting is None and all(walking):
            both.append(now)

    both = []
    overlap = live(pets, pair, 3000, each=look)
    assert overlap < 1.5
    assert all(walked)  # по очереди гуляют оба
    # Вдвоём ходят только мгновение, пока уступают дорогу.
    assert len(both) * 0.05 < 30


def test_newcomer_on_the_same_spot_makes_room():
    pets, pair = couple(places=(500, 500)), Pair(BALANCE.pair, random.Random(3))
    live(pets, pair, 12)
    assert abs(pets[0].x - pets[1].x) >= SIZE * 0.9


def test_corner_is_not_a_trap():
    pets, pair = couple(places=(60, 40)), Pair(BALANCE.pair, random.Random(3))
    live(pets, pair, 20)
    assert abs(pets[0].x - pets[1].x) >= SIZE * 0.9


@pytest.mark.parametrize("calm", [True, False])
def test_both_are_quiet_while_you_study(calm):
    rule = PairRule({"from": 1, "to": 1}, {"from": 0.5, "to": 0.5}, 9, BALANCE.pair.manners)
    pets, pair, seen = couple(), Pair(rule, random.Random(4)), []
    live(pets, pair, 30, calm=calm, working=True)
    live(pets, pair, 1200, start=30, calm=calm, working=True, each=lambda _: seen.append(
        (pair.meeting, *(pet.state for pet in pets))
    ))
    assert {meeting for meeting, *_ in seen} == {None}
    if calm:
        assert not {state for _, *states in seen for state in states} & AWAKE


@pytest.mark.parametrize("name, states", [
    (GREET, {State.HAPPY, State.STRETCH}), (NAP, {State.YAWN, State.SLEEP}), (CHASE, {State.HAPPY}),
])
def test_meetings(name, states):
    rule = PairRule({"from": 60, "to": 60}, {"from": 0.2, "to": 0.2}, 9, {"cat_fox": {name: 1}})
    pets, pair = couple(), Pair(rule, random.Random(1))
    seen, met, together = [set(), set()], [], []

    def look(now):
        if pair.meeting:
            met.append(now)
        for index, pet in enumerate(pets):
            seen[index].add(pet.state)
        if {pet.state for pet in pets} <= states | {State.STAND} and met:
            together.append(abs(pets[0].x - pets[1].x) / SIZE)

    live(pets, pair, 60, each=look)
    assert met and seen[0] & states and seen[1] & states
    assert min(together) < 1.6 and len(met) * 0.05 < 26


def test_meeting_stops_when_work_begins():
    rule = PairRule({"from": 60, "to": 60}, {"from": 0.01, "to": 0.01}, 20, {"cat_fox": {CHASE: 1}})
    pets, pair = couple(places=(300, 1500)), Pair(rule, random.Random(1))
    live(pets, pair, 5)
    assert pair.meeting == CHASE
    live(pets, pair, 1, start=5, working=True)
    assert pair.meeting is None


def test_keeps_off_the_cursor_and_the_caret():
    pets, pair = couple(places=(300, 1500)), Pair(BALANCE.pair, random.Random(5))
    point = 900, 1000
    covered = 0
    for tick in range(20000):
        if tick % 10 == 0:
            pair.step(tick * 0.05, pets, ("fox", "cat"), SIZE)
            for pet in pets:
                pet.keep_off = (point,)
        for pet in pets:
            pet.update(0.05)
            covered += abs(pet.x - point[0]) < SIZE / 2 and pet.motion is Motion.GROUND
    assert not covered


def test_left_alone_he_is_free_again():
    pets, pair = couple(), Pair(BALANCE.pair, random.Random(1))
    live(pets, pair, 5)
    pair.step(6, [None, pets[1]], ("fox", "cat"), SIZE)
    assert pair.awake == 1 and not pets[1].resting and pets[1].neighbour is None


@pytest.mark.parametrize("old, new", [
    ("turn_minutes = { from = 3, to = 7 } ", "turn_minutes = { from = 9, to = 7 } "),
    ("greet = 3, nap = 2", "greet = 3, dance = 2"), ("distance = 9 ", "far = 9 "),
])
def test_mistakes_in_numbers(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BalanceError):
        load_balance(path)


def test_file_from_the_previous_version_still_works(tmp_path):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    start, end = text.index("[pair]"), text.index("# Опыт до следующего уровня")
    path = tmp_path / "balance.toml"
    path.write_text(text[:start] + text[end:], encoding="utf-8")
    assert load_balance(path).pair == PairRule()


# --- база: бесплатно только один раз ----------------------------------------


def test_first_choice_is_free_and_the_next_costs_the_same():
    db = Database(":memory:")
    assert db.companion() == {"species": None, "hidden": None, "lead": "main"}
    assert not db.choose_companion("fox", 1000)  # такой уже есть
    assert db.choose_companion("cat", 1000) and db.coins() == 0
    assert not db.choose_companion("panda", 1000)
    db.save_companion(hidden="second")
    assert not db.choose_companion("panda", 1000)  # скрыть и выбрать заново не получится
    db.add_coins(1500)
    assert not db.change_species("cat", 1000)  # и поменяться ролями тоже
    assert db.choose_companion("panda", 1000) and db.coins() == 500
    assert db.species() == "fox"
    db.close()


# --- вся программа ----------------------------------------------------------


@pytest.fixture
def world(monkeypatch, tmp_path):
    qt = QApplication.instance() or QApplication([])
    world = SimpleNamespace(now=100.0, monitors=[SCREEN], windows=[], places={}, sent=[], played=[])

    def window_rect(hwnd):
        left, top = world.places.get(hwnd, (0, 0))
        return Rect(left, top, left + SIZE, top + SIZE)

    fake = pet_window.desktop
    monkeypatch.setattr(fake, "monitors", lambda: world.monitors)
    monkeypatch.setattr(fake, "windows", lambda: world.windows)
    monkeypatch.setattr(fake, "visible_cursor", lambda: None)
    monkeypatch.setattr(fake, "caret_position", lambda: None)
    monkeypatch.setattr(fake, "window_rect", window_rect)
    monkeypatch.setattr(fake, "work_area", lambda x, y: SCREEN.work)
    monkeypatch.setattr(
        fake, "move_window", lambda hwnd, x, y: world.places.__setitem__(hwnd, (x, y))
    )
    clock = SimpleNamespace(monotonic=lambda: world.now)
    for module in ("fox.ui.pet_window.time", "fox.app.time", "fox.system.desktop.time"):
        monkeypatch.setattr(module, clock)
    monkeypatch.setattr("fox.app.sound.play", world.played.append)
    phrases = {kind.id: load_phrases(species=kind, kinds=KINDS) for kind in KINDS}

    def launch():
        app = world.app = FoxApp(qt, tmp_path, BALANCE, KINDS, phrases)
        monkeypatch.setattr(app.tray, "showMessage", lambda *args: world.sent.append(args[1]))
        app.service._sample = lambda _: None
        app.service._idle = lambda: 0
        app.rewards._news = []
        app.pet_window.start()
        app._regroup()
        if app.trips.story_waits:
            app.pet_window.come_back()
        return app

    def wait(seconds):
        app = world.app
        for tick in range(round(seconds * 20)):
            world.now += 0.05
            for window in (app.pet_window, app.friend_window):
                if window.isVisible():
                    window._tick()
                if tick % 10 == 0 and window._scan_timer.isActive():
                    window.scan()

    def work(minutes):
        start = datetime.now().replace(hour=12)
        world.app.service._save_segment(Segment(
            "a.exe", Category.STUDY, start, start + timedelta(minutes=minutes), minutes * 60,
        ))

    def restart():
        world.app.close()
        for window in (world.app.pet_window, world.app.friend_window):
            window.close()
        return launch()

    world.wait, world.work, world.restart = wait, work, restart
    launch()
    wait(1)
    world.app.bubble.clear_all()
    yield world
    world.app.close()
    for window in (world.app.pet_window, world.app.friend_window):
        window.close()


def seen(app):
    return [w.isVisible() for w in (app.pet_window, app.friend_window)]


def test_second_does_not_come_uninvited(world):
    app = world.app
    assert seen(app) == [True, False] and app.game.friend is None
    assert not app.friend_window._scan_timer.isActive() and not app.friend_window._timer.isActive()
    assert not any(action.isVisible() for action in app.tray.pet_actions.values())


def test_hide_and_show_either_of_two(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(3)
    assert seen(app) == [True, True] and app.game.friend is CAT
    assert abs(app.pet.x - app.friend.x) > SIZE * 0.9
    actions = app.tray.pet_actions
    actions[SECOND].trigger()
    assert seen(app) == [True, False] and not actions[MAIN].isEnabled()
    actions[SECOND].trigger()
    assert seen(app) == [True, True]
    world.wait(3)

    coins = app.game.coins()
    place = app.friend.x
    actions[MAIN].trigger()  # остался второй, и стоит он там же
    assert seen(app) == [True, False] and app.game.species is CAT and app.game.main is FOX
    assert app.pet.x == place and app.pet_window._look.body == CAT.body
    assert app.tray.toolTip() == "Котёнок" and not actions[SECOND].isEnabled()
    app = world.restart()
    assert app.game.species is CAT and seen(app) == [True, False]
    place = app.pet.x
    app.tray.pet_actions[MAIN].trigger()
    assert seen(app) == [True, True] and app.game.friend is CAT and app.game.species is FOX
    assert app.friend.x == place and abs(app.pet.x - place) > SIZE
    assert app.game.coins() == coins and app.database.species() == "fox"


def test_settings_do_the_same(world):
    tab = world.app.main_window.settings_tab
    assert not tab.second_button.isHidden() and tab.pet_boxes[MAIN].isHidden()
    world.app.game.choose_second(PANDA)
    assert tab.second_button.isHidden() and not tab.pet_boxes[MAIN].isHidden()
    tab.pet_boxes[MAIN].click()
    assert world.app.game.hidden == MAIN and not tab.pet_boxes[SECOND].isEnabled()
    tab.pet_boxes[MAIN].click()
    assert world.app.game.hidden is None and seen(world.app) == [True, True]


def test_full_hiding_still_works(world):
    app = world.app
    app.game.choose_second(CAT)
    app.tray.hide_action.trigger()
    assert seen(app) == [False, False]
    app.tray.hide_action.trigger()
    assert seen(app) == [True, True]


def test_important_message_is_said_once(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    said = []
    app.bubble.say, say = lambda text: (said.append(text), say(text)), app.bubble.say
    app._remind("Пора отдохнуть")
    assert said == ["Пора отдохнуть"] and world.sent == []
    app._remark(None, "болтовня")  # пока висит важное, никто не болтает
    assert app.bubble.text() == "Пора отдохнуть" and app.bubble._pet_window is app.pet_window


def test_one_goes_on_a_trip_and_the_other_takes_over(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    app.trips.start(Length.SHORT)
    world.wait(30)
    assert seen(app) == [False, True] and app.voice is app.friend_window
    app._remind("Пора отдохнуть")
    assert app.bubble._pet_window is app.friend_window and world.sent == []
    app.bubble.clear_all()

    before = app.database.income(datetime.now().date())
    world.work(BALANCE.trips[Length.SHORT].minutes)
    paid = app.database.income(datetime.now().date())
    trip = BALANCE.trips[Length.SHORT].coins
    assert not before and paid["trip"] == trip
    assert len(app.database.chests()) == 1
    assert app.friend_window._chest_at is None and app.pet_window._chest_at is not None
    world.wait(20)
    assert seen(app) == [True, True] and app.voice is app.pet_window


def test_hidden_on_the_way_comes_back_hidden(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    app.trips.start(Length.SHORT)
    world.wait(30)
    app.tray.pet_actions[MAIN].trigger()
    assert app.game.species is FOX and seen(app) == [False, True]  # поход продолжается
    world.work(BALANCE.trips[Length.SHORT].minutes)
    assert app.game.species is CAT and seen(app) == [True, False] and app.pet_window.at_home


def test_focus_keeps_both_quiet(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(3)
    app.focus.start()
    world.wait(30)
    assert app.pet.state is State.STUDY and app.friend.resting
    states = set()
    for _ in range(100):
        world.wait(1)
        states.add(app.friend.state)
    assert not states & AWAKE
    app.focus.stop()


def test_full_screen_hides_both_and_the_free_monitor_takes_both(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    world.windows = [WindowInfo(1, SCREEN.bounds, has_caption=False)]
    world.wait(3)
    assert seen(app) == [False, False]
    world.monitors = [SCREEN, SIDE]
    world.wait(8)
    assert seen(app) == [True, True] and app.pet.x < 0 and app.friend.x < 0


def test_no_room_for_two(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    narrow = Rect(0, 0, 280, 1032)
    world.monitors = [Monitor(Rect(0, 0, 280, 1080), narrow, "main")]
    world.wait(2)
    assert seen(app) == [True, False]
    world.monitors = [SCREEN]
    world.wait(2)
    assert seen(app) == [True, True]


def test_only_one_hunts_and_plays(world):
    app = world.app
    app.game.choose_second(CAT)
    world.wait(2)
    asked = []
    for window in (app.pet_window, app.friend_window):
        window._watch_cursor = lambda w=window: asked.append(w)
    for awake in (0, 1):
        app.pair.awake = awake
        world.wait(1)
        asked.clear()
        world.wait(2)
        assert set(asked) == {(app.pet_window, app.friend_window)[awake]}


def test_working_category_reaches_the_pair(world):
    app = world.app
    app.game.choose_second(CAT)
    app.service.last = Observation(Status.COUNTING, "a.exe", Category.CREATIVE)
    world.wait(2)
    assert app.pet.resting and app.friend.resting


def test_second_window_shares_the_picture(world, monkeypatch):
    app = world.app
    app.game.choose_second(CAT)
    calls = []
    monkeypatch.setattr(pet_window.desktop, "windows", lambda: calls.append(1) or [])
    world.wait(10)
    assert len(calls) <= 22  # столько же, сколько для одного

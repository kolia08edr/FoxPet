"""Занятия от скуки и вещи, которые оживают."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import random
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fox.app import default_data_dir, instance_name
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.boredom import Boredom, BoredomRule
from fox.core.items import Look
from fox.core.pet import AMUSEMENTS, Motion, Pet, PetConfig, State
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo
from fox.ui import pet_window
from fox.ui.pet_window import BELL, HEADPHONES, PetWindow
from fox.ui.sprites import SPRITES_DIR

RULE = BoredomRule({"from": 4, "to": 12}, {"from": 2, "to": 6}, 1, 45)
FLOOR = Platform(FLOOR_ID, 0, 1920, 1032)
SHELF = Platform(7, 600, 760, 500)
HALF = 48
GAMES = AMUSEMENTS - {State.MUSIC}


def grounded(platform=FLOOR, x=700):
    pet = Pet(x, platform.y, rng=random.Random(1))
    pet.set_platforms([platform])
    pet.update(0.01)
    assert pet.state is State.STAND and pet.motion is Motion.GROUND
    return pet


# --- когда и во что играть --------------------------------------------------


def history(boredom, pet, hours, headphones=False):
    """[(секунда, занятие)]: лисёнок всё время просто стоит."""
    found = []
    for tick in range(round(hours * 7200)):
        if state := boredom.pick(tick / 2, pet, HALF, headphones):
            found.append((tick / 2, state))
    return found


def test_games_are_rare_and_do_not_repeat():
    found = history(Boredom(RULE, random.Random(3)), grounded(), 40)
    pauses = [b - a for (a, _), (b, _) in zip([(0, None), *found], found)]
    assert 4 * 60 <= min(pauses) and max(pauses) <= 12 * 60 + 1
    assert len(set(pauses)) > len(pauses) / 2  # вразнобой
    states = [state for _, state in found]
    assert set(states) == GAMES
    assert all(len({*three}) == 3 for three in zip(states, states[1:], states[2:]))


def test_music_needs_headphones():
    found = history(Boredom(RULE, random.Random(3)), grounded(), 10, headphones=True)
    assert {state for _, state in found} == AMUSEMENTS


def test_can_be_switched_off():
    never = {"from": 0, "to": 0}
    assert history(Boredom(BoredomRule(never, never, 1, 45)), grounded(), 5, headphones=True) == []


@pytest.mark.parametrize("state", [
    State.SLEEP, State.STUDY, State.SAD, State.HAPPY, State.PETTED, State.CATCH, State.WALK,
])
def test_only_when_he_just_stands(state):
    pet = grounded()
    pet._enter(state)
    assert history(Boredom(RULE, random.Random(3)), pet, 2) == []


def test_does_not_start_right_after_other_things():
    boredom, pet = Boredom(RULE, random.Random(3)), grounded()
    boredom.pick(0, pet, HALF)
    pet.force(State.STUDY)
    boredom.pick(5000, pet, HALF)
    pet.force(None)
    assert boredom.pick(5059, pet, HALF) is None
    assert boredom.pick(5060, pet, HALF) in GAMES


def test_needs_room_to_dig_and_run():
    shelf = grounded(SHELF, x=SHELF.left)
    assert {s for _, s in history(Boredom(RULE, random.Random(3)), shelf, 20)} == {
        State.TAIL, State.SNEEZE}
    middle = grounded(SHELF, x=680)
    assert {s for _, s in history(Boredom(RULE, random.Random(3)), middle, 20)} == {
        State.TAIL, State.SNEEZE, State.DIG}


# --- поведение --------------------------------------------------------------


@pytest.mark.parametrize("state", sorted(AMUSEMENTS))
def test_ends_by_itself(state):
    pet = grounded()
    x = pet.x
    assert pet.amuse(state, HALF) and not pet.amuse(State.TAIL, HALF)
    time_left = getattr(pet.config, f"{state.value}_time")
    for _ in range(round(time_left * 30) - 2):
        pet.update(1 / 30)
        assert pet.state is state
    for _ in range(4):
        pet.update(1 / 30)
    assert pet.state is State.STAND
    assert (pet.x != x) == (state is State.BUTTERFLY)


@pytest.mark.parametrize("state", sorted(AMUSEMENTS))
@pytest.mark.parametrize("interrupt, after", [
    (Pet.calm, State.STAND), (Pet.cheer, State.HAPPY), (Pet.poke, State.HAPPY),
    (Pet.stroke, State.PETTED), (Pet.grab, State.HANG), (Pet.stretch, State.STRETCH),
    (lambda pet: pet.force(State.STUDY), State.STUDY), (lambda pet: pet.force(State.SAD), State.SAD),
    (lambda pet: pet.run_in([FLOOR], 100, 1032, 1), State.WALK),
])
def test_is_interrupted_at_once(state, interrupt, after):
    pet = grounded()
    pet.amuse(state, HALF)
    for _ in range(40):
        pet.update(1 / 30)
    x = pet.x
    interrupt(pet)
    assert pet.state is after
    if after is not State.WALK:
        assert pet.x == x


def test_calm_leaves_other_states_alone():
    pet = grounded()
    pet._enter(State.SLEEP)
    assert not pet.calm() and pet.state is State.SLEEP


@pytest.mark.parametrize("x", [48, 100, 960, 1800, 1872])
def test_butterfly_does_not_lead_him_over_the_edge(x):
    pet = grounded(x=x)
    pet.amuse(State.BUTTERFLY, HALF)
    while pet.state is State.BUTTERFLY:
        pet.update(0.1)
        assert FLOOR.left + HALF <= pet.x <= FLOOR.right - HALF


def test_stops_when_the_window_becomes_narrow():
    pet = grounded(SHELF, x=700)
    pet.amuse(State.DIG, HALF)
    pet.set_platforms([Platform(SHELF.id, 600, 730, 500)])
    pet.update(0.03)
    assert pet.state is State.STAND and pet.motion is Motion.GROUND


def test_time_matches_the_drawings():
    states = json.loads((SPRITES_DIR / "animations.json").read_text(encoding="utf-8"))["states"]
    for state in AMUSEMENTS:
        info = states[state.value]
        seconds = getattr(PetConfig(), f"{state.value}_time")
        rounds = seconds * 1000 / info["frame_ms"] / len(info["heads"])
        assert rounds == pytest.approx(round(rounds)) and rounds >= 1


# --- balance.toml -----------------------------------------------------------


@pytest.mark.parametrize("old, new", [
    ("pause_minutes = { from = 4, to = 12 }", "pause_minutes = 4"),
    ("pause_minutes = { from = 4, to = 12 }", "pause_minutes = { from = 4 }"),
    ("pause_minutes = { from = 4, to = 12 }", "pause_minutes = { from = 14, to = 12 }"),
    ("bell_pause_seconds = 45", ""),
    ("[boredom]", "[bored]"),
])
def test_mistakes_in_balance(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(BalanceError, match="boredom"):
        load_balance(path)


def test_things_that_come_alive_exist():
    assert {HEADPHONES, BELL} <= {item.id for item in load_balance().items}


def test_other_database_may_have_its_own_fox(tmp_path):
    usual = instance_name(default_data_dir())
    assert usual == "FoxPetSingleInstance"  # как в прошлых версиях
    assert len({usual, instance_name(tmp_path), instance_name(tmp_path / "a")}) == 3
    assert instance_name(tmp_path / "a" / "..") == instance_name(Path(str(tmp_path).upper()))


# --- окно -------------------------------------------------------------------

MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
GAME = WindowInfo(1, MAIN.bounds, has_caption=False)
VIDEO = WindowInfo(2, LEFT.bounds, has_caption=False)


@pytest.fixture
def desk(monkeypatch):
    QApplication.instance() or QApplication([])
    desk = SimpleNamespace(now=100.0, windows=[], places={}, cursor=(0, 0), wanted=State.DIG,
                           postponed=[], rung=[])

    def window_rect(hwnd):
        left, top = desk.places.get(hwnd, (0, 0))
        return Rect(left, top, left + 96, top + 96)

    fake = pet_window.desktop
    monkeypatch.setattr(fake, "monitors", lambda: [MAIN, LEFT])
    monkeypatch.setattr(fake, "windows", lambda: desk.windows)
    monkeypatch.setattr(fake, "cursor_position", lambda: desk.cursor)
    monkeypatch.setattr(fake, "window_rect", window_rect)
    monkeypatch.setattr(
        fake, "move_window", lambda hwnd, x, y: desk.places.__setitem__(hwnd, (x, y))
    )
    monkeypatch.setattr(pet_window, "time", SimpleNamespace(monotonic=lambda: desk.now))
    boredom = SimpleNamespace(
        pick=lambda seconds, pet, half, headphones: desk.wanted, postpone=desk.postponed.append,
    )
    desk.window = PetWindow(grounded(), Look(), None, boredom, bell_pause=45)
    desk.window.jingled.connect(lambda: desk.rung.append(desk.now))
    desk.window.start()
    desk.window.scan()  # играть начинает, только когда его уже видно
    desk.postponed.clear()
    desk.pet = desk.window.pet

    def wait(seconds):
        for _ in range(round(seconds / 0.5)):
            desk.now += 0.5
            desk.window.scan()

    def press(kind=QMouseEvent.Type.MouseButtonPress):
        button = Qt.MouseButton.LeftButton
        event = QMouseEvent(kind, QPointF(5, 5), QPointF(0, 0), button, button,
                            Qt.KeyboardModifier.NoModifier)
        released = kind is QMouseEvent.Type.MouseButtonRelease
        (desk.window.mouseReleaseEvent if released else desk.window.mousePressEvent)(event)

    desk.wait, desk.press = wait, press
    yield desk
    desk.window.close()


def drawn(desk):
    return desk.window._drawn[0]


def test_plays_in_the_window_and_every_frame_is_shown(desk):
    assert desk.pet.state is State.DIG
    desk.wanted = None
    frames = set()
    while desk.pet.state is State.DIG:
        frames.add(desk.window._drawn[1])
        desk.now += 0.07
        desk.window._tick()
    assert frames == set(range(24))


def test_press_stops_him_at_once(desk):
    desk.press()
    assert drawn(desk) is State.STAND
    desk.wait(5)
    assert desk.pet.state is not State.DIG  # пока кнопка нажата, не начинает
    desk.press(QMouseEvent.Type.MouseButtonRelease)
    assert drawn(desk) is State.HAPPY


def test_pause_stops_and_forbids(desk):
    desk.window.set_paused(True)
    assert drawn(desk) is State.STAND
    desk.wait(3)
    assert desk.pet.state is not State.DIG and desk.postponed
    desk.window.set_paused(False)
    desk.pet._enter(State.STAND)
    desk.wait(0.5)
    assert desk.pet.state is State.DIG


@pytest.mark.parametrize("window", [GAME, VIDEO])
def test_does_not_play_while_any_monitor_is_busy(desk, window):
    desk.windows = [window]
    desk.window.scan()
    assert desk.pet.state is not State.DIG
    for _ in range(40):
        desk.wait(0.5)
        assert desk.pet.state is not State.DIG
    assert desk.window.isVisible() and (desk.pet.x < 0) == (window is GAME)


def test_hidden_fox_does_not_continue_the_old_game(desk):
    desk.window.set_hidden_by_user(True)
    assert desk.pet.state is State.STAND
    desk.wanted = None
    desk.window.set_hidden_by_user(False)
    assert desk.postponed == [desk.now] and drawn(desk) is State.STAND


def test_taking_headphones_off_stops_the_music(desk):
    desk.window.set_look(Look(hat=HEADPHONES))
    desk.pet._enter(State.MUSIC)
    desk.window.set_look(Look(hat=HEADPHONES, thing="scarf"))
    assert desk.pet.state is State.MUSIC
    desk.window.set_look(Look(hat="beanie"))
    assert drawn(desk) is State.STAND


def test_bell_rings_only_when_walking_and_not_often(desk):
    desk.wanted = None
    desk.window.set_look(Look(thing=BELL))
    desk.pet._enter(State.SLEEP)
    desk.wait(5)
    assert desk.rung == []
    for _ in range(400):
        desk.pet._enter(State.WALK)
        desk.wait(0.5)
    assert len(desk.rung) == 5
    assert min(b - a for a, b in zip(desk.rung, desk.rung[1:])) >= 45
    desk.window.set_look(Look(thing="scarf"))
    desk.pet._enter(State.WALK)
    desk.now += 100
    desk.window.scan()
    assert len(desk.rung) == 5


def test_bell_does_not_ring_during_a_game(desk):
    desk.windows, desk.wanted = [VIDEO], None
    desk.window.set_look(Look(thing=BELL))
    desk.pet._enter(State.WALK)
    desk.wait(2)
    assert desk.rung == []

"""Игра с курсором: частота, сцена от начала до конца и то, что она никому не мешает."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import random
from dataclasses import replace
from types import SimpleNamespace

import pytest
from PySide6.QtWidgets import QApplication

from fox.core.balance import load_balance
from fox.core.cursor import CursorPlay, CursorRule
from fox.core.pet import GAP, HUNT, Motion, Pet, Prey, State
from fox.core.species import load_species
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo
from fox.ui import pet_window
from fox.ui.pet_window import PetWindow

RULE = load_balance().cursor
SURE = replace(RULE, chance=1)
KINDS = load_species()
FOX, CAT, PANDA = KINDS
FLOOR = Platform(FLOOR_ID, 0, 1920, 1032)
SHELF = Platform(7, 600, 900, 500)
SIZE = 96
each_kind = pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)


# --- когда ------------------------------------------------------------------


def test_cursor_must_move_nearby():
    play, pet = CursorPlay(SURE), (500, 1000)
    assert not play.wants(0, (700, 950), pet, 100)  # прошлого положения ещё нет
    assert not play.wants(1, (700, 950), pet, 100)
    assert play.wants(2, (710, 950), pet, 100)
    for cursor in ((510, 950), (1100, 950), (700, 500), (700, 1100)):  # на нём, далеко, выше, ниже
        assert not play.wants(3, cursor, pet, 100)
    assert not play.wants(4, None, pet, 100)
    assert not play.wants(5, (700, 950), pet, 100)  # только что появился, а не сдвинулся


def hunts(kind, reading=False, hours=40):
    """Минуты между играми, если мышь всё время ходит рядом."""
    play, starts = CursorPlay(RULE, random.Random(5), kind.playful), []
    for tick in range(hours * 7200):
        if play.wants(tick / 2, (700 + tick % 2, 950), (500, 1000), 100, reading):
            play.started(tick / 2)
            starts.append(tick / 2)
    return [(b - a) / 60 for a, b in zip(starts, starts[1:])]


@each_kind
def test_often_when_the_mouse_is_near(kind):
    pauses = hunts(kind)
    assert 2 <= sum(pauses) / len(pauses) <= 4 and min(pauses) > 1


@each_kind
def test_rarely_with_a_book(kind):
    pauses = hunts(kind, reading=True)
    assert 10 <= sum(pauses) / len(pauses) <= 20


def test_does_not_start_as_soon_as_the_book_is_opened():
    play = CursorPlay(SURE)
    play.wants(0, (700, 950), (500, 1000), 100)
    assert not play.wants(1, (701, 950), (500, 1000), 100, reading=True)
    assert play.wants(1 + RULE.study_pause_minutes["from"] * 60, (702, 950), (500, 1000), 100, True)


@pytest.mark.parametrize("change", [
    {"chance": 2}, {"pause_minutes": 5}, {"pause_minutes": {"from": 3, "to": 1}},
    {"study_pause_minutes": {"from": 3}},
])
def test_mistakes_in_the_rule(change):
    with pytest.raises(ValueError, match="cursor"):
        CursorRule(**{**vars(RULE), **change})


# --- сцена ------------------------------------------------------------------


def grounded(kind=FOX, platform=FLOOR, x=700, seed=1, **config):
    pet = Pet(x, platform.y, replace(kind.motion, **config), random.Random(seed))
    pet.set_platforms([platform])
    pet.update(0.01)
    return pet


def overlaps(pet, prey, margin=0):
    bottom = pet.y - pet.lift
    return abs(prey.x - pet.x) < SIZE / 2 + margin and bottom - SIZE - margin < prey.y < bottom + margin


def scene(pet, where, seconds=30, may_leave_book=False):
    """[состояния по порядку]. where(t) — где курсор, None — пропал."""
    assert pet.play(where(0), may_leave_book)
    states = [pet.state]
    for tick in range(round(seconds * 30)):
        pet.aim(where(tick / 30))
        pet.update(1 / 30)
        if pet.state is not states[-1]:
            states.append(pet.state)
        if not pet.hunting:
            break
    assert not pet.hunting and pet.motion is Motion.GROUND and pet.lift == 0
    return states


def still(x, y=960):
    return lambda _: Prey(x, y, SIZE)


@pytest.mark.parametrize("luck, end", [(1, State.PROUD), (0, State.FLOP)])
@pytest.mark.parametrize("kind", [FOX, CAT], ids=lambda kind: kind.id)
def test_the_scene_has_a_beginning_and_an_end(kind, luck, end):
    pet = grounded(kind, lazy_chance=0, again_chance=0, catch_luck=luck)
    assert scene(pet, still(1050)) == [
        State.NOTICE, State.STALK, State.POISE, State.CATCH, end, State.STAND]


def test_panda_reaches_with_a_paw_or_lies_down():
    pet = grounded(PANDA, lazy_chance=0, again_chance=0, catch_luck=1)
    lifts = []
    states = scene(pet, lambda t: lifts.append(pet.lift) or Prey(860, 960, SIZE))
    assert states == [
        State.NOTICE, State.STALK, State.POISE, State.CATCH, State.PROUD, State.STAND]
    assert set(lifts) == {0}
    assert State.LOUNGE in scene(grounded(PANDA, lazy_chance=1), still(860))
    assert scene(grounded(PANDA, lazy_chance=0, stalk_time=4), still(1150))[-2:] == [State.LOUNGE, State.STAND]


def test_panda_waits_for_the_cursor_to_come_down():
    """Высоко не достать: выжидает и тянется, когда курсор опустится."""
    def cursor(t):
        return Prey(830, 700 if t < 5 else 960, SIZE)

    patient = scene(grounded(PANDA, lazy_chance=0, again_chance=0, catch_luck=1), cursor)
    assert patient.count(State.CATCH) == 1 and State.PROUD in patient
    hasty = scene(grounded(PANDA, lazy_chance=0, again_chance=0, catch_luck=1, patience=0), cursor)
    assert State.PROUD not in hasty


def test_cat_tries_again():
    pet = grounded(CAT, lazy_chance=0, catch_luck=0, again_chance=1)
    assert scene(pet, still(1000), 60).count(State.CATCH) == 3


@each_kind
def test_looks_after_the_cursor_that_ran_away(kind):
    for gone in (None, Prey(1900, 960, SIZE), Prey(900, 100, SIZE)):
        pet = grounded(kind, lazy_chance=0)
        states = scene(pet, lambda t: Prey(1000, 960, SIZE) if t < 0.3 else gone)
        assert states == [State.NOTICE, State.WATCH, State.STAND]


def test_eyes_and_body_follow_the_cursor():
    pet = grounded()
    pet.play(Prey(900, 960, SIZE))
    assert pet.facing == 1 and pet.pose == 0
    pet.aim(Prey(500, 800, SIZE))
    pet.update(0.03)
    assert pet.facing == -1 and pet.pose == 1


@each_kind
@pytest.mark.parametrize("platform", [FLOOR, SHELF], ids=["floor", "shelf"])
def test_never_gets_under_a_resting_cursor_and_stays_on_the_surface(kind, platform):
    rng = random.Random(3)
    for seed in range(150):
        pet = grounded(kind, platform, rng.uniform(platform.left + 30, platform.right - 30), seed)
        prey = Prey(pet.x + rng.choice((-1, 1)) * rng.uniform(GAP, 5) * SIZE,
                    pet.y - rng.uniform(-0.4, 4) * SIZE, SIZE, ceiling=0)
        pet.play(prey)
        while pet.hunting:
            pet.aim(prey)
            pet.update(1 / 30)
            assert not overlaps(pet, prey, 5), (seed, pet.state)
            assert platform.left <= pet.x <= platform.right and pet.y == platform.y
            assert pet.y - pet.lift - SIZE >= 0


def test_does_not_jump_above_the_monitor():
    high = Platform(7, 300, 1500, 130)
    pet = grounded(platform=high)
    pet.play(Prey(900, 60, SIZE, ceiling=0))
    top = pet.y
    while pet.hunting:
        pet.update(1 / 30)
        top = min(top, pet.y - pet.lift - SIZE)
    assert top >= 0


def in_the_air():
    pet = grounded(lazy_chance=0)
    pet.play(Prey(850, 960, SIZE))
    while pet.lift < 30:
        pet.update(1 / 30)
    return pet


@pytest.mark.parametrize("stop", [
    lambda pet: pet.calm(), lambda pet: pet.force(State.STUDY), lambda pet: pet.cheer(),
    lambda pet: pet.set_platforms([]),
])
def test_interrupted_jump_lands_smoothly(stop):
    pet = in_the_air()
    before = pet.y - pet.lift
    stop(pet)
    assert pet.motion is Motion.FALL and pet.lift == 0 and pet.y == pytest.approx(before)
    pet.set_platforms([FLOOR])
    for _ in range(30):
        pet.update(1 / 30)
    assert pet.motion is Motion.GROUND and pet.y == FLOOR.y
    assert not pet.hunting and pet.state is (pet.forced_state or pet.state)


def test_can_be_taken_out_of_the_air():
    pet = in_the_air()
    pet.grab()
    assert pet.lift == 0 and pet.state is State.HANG


def test_book_and_focus():
    pet, prey = grounded(), Prey(900, 960, SIZE)
    pet.force(State.STUDY)
    assert not pet.play(prey)  # фокус-сессия
    assert scene(pet, still(900), 40, may_leave_book=True)[-1] is State.STUDY
    for state in (State.SLEEP, State.SAD, State.PETTED, State.TAIL):
        pet.force(None)
        pet._enter(state)
        assert not pet.play(prey, may_leave_book=True)
    pet.grab()
    assert not pet.play(prey)


# --- окно -------------------------------------------------------------------

MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
GAME = WindowInfo(2, LEFT.bounds, has_caption=False)


@pytest.fixture
def desk(monkeypatch):
    QApplication.instance() or QApplication([])
    desk = SimpleNamespace(now=100.0, windows=[], places={}, cursor=(850, 960), button=False,
                           watched=[])

    def window_rect(hwnd):
        left, top = desk.places.get(hwnd, (0, 0))
        return Rect(left, top, left + SIZE, top + SIZE)

    class Watch:
        active = False

        def __init__(self, used):
            desk.use_mouse = used

        def start(self):
            if not self.active:
                self.active = True
                desk.watched.append(True)

        def stop(self):
            if self.active:
                self.active = False
                desk.watched.append(False)

    fake = pet_window.desktop
    monkeypatch.setattr(fake, "monitors", lambda: [MAIN, LEFT])
    monkeypatch.setattr(fake, "windows", lambda: desk.windows)
    monkeypatch.setattr(fake, "cursor_position", lambda: desk.cursor)
    monkeypatch.setattr(fake, "visible_cursor", lambda: desk.cursor)
    monkeypatch.setattr(fake, "window_rect", window_rect)
    monkeypatch.setattr(
        fake, "move_window", lambda hwnd, x, y: desk.places.__setitem__(hwnd, (x, y))
    )
    monkeypatch.setattr(pet_window.mouse, "MouseWatch", Watch)
    monkeypatch.setattr(pet_window.mouse, "pressed", lambda: desk.button)
    monkeypatch.setattr(pet_window, "time", SimpleNamespace(monotonic=lambda: desk.now))
    desk.pet = grounded(lazy_chance=0, again_chance=0)
    desk.window = PetWindow(desk.pet, play=CursorPlay(SURE, random.Random(1)))
    desk.window.start()

    def start():
        """Курсор шевельнулся рядом."""
        for _ in range(2):
            desk.now += 0.5
            if desk.cursor:
                desk.cursor = desk.cursor[0] + 1, desk.cursor[1]
            desk.window.scan()

    def until(state):
        for _ in range(900):
            if desk.pet.state is state:
                return
            desk.now += 1 / 30
            desk.window._tick()
        raise AssertionError(f"не дошёл до {state}")

    desk.start, desk.until = start, until
    yield desk
    desk.window.close()


def test_mouse_is_watched_only_during_the_play(desk):
    assert desk.watched == []
    desk.start()
    assert desk.pet.state is State.NOTICE and desk.watched == [True]
    desk.until(State.STAND)
    assert desk.watched == [True, False]


@pytest.mark.parametrize("state", [State.NOTICE, State.STALK, State.POISE, State.CATCH, State.PROUD])
def test_click_or_wheel_ends_it_at_once(desk, state):
    desk.pet.config = replace(desk.pet.config, catch_luck=1)
    desk.cursor = (1050, 960)
    desk.start()
    desk.until(state)
    desk.use_mouse()
    assert not desk.pet.hunting and desk.window._drawn[0] is State.STAND
    assert desk.watched[-1] is False


def test_pressed_button_ends_it_and_does_not_let_it_start(desk):
    desk.start()
    desk.button = True
    desk.now += 0.03
    desk.window._tick()
    assert not desk.pet.hunting
    desk.window._play._next = 0
    desk.start()
    assert not desk.pet.hunting


def test_cursor_on_the_pet_ends_it(desk):
    desk.start()
    desk.cursor = (int(desk.pet.x), int(desk.pet.y) - 40)
    desk.now += 0.03
    desk.window._tick()
    assert not desk.pet.hunting


def test_beside_a_game_plays_only_with_a_cursor_that_is_here(desk):
    desk.windows = [GAME]
    for cursor in (None, (-500, 960)):  # спрятан игрой, на её мониторе
        desk.cursor = cursor
        desk.start()
        assert not desk.pet.hunting
    desk.cursor = (850, 960)
    desk.start()
    assert desk.pet.state is State.NOTICE
    desk.cursor = None  # вернулся в игру
    desk.now += 0.03
    desk.window._tick()
    assert desk.pet.state is State.WATCH


def test_not_in_focus_session(desk):
    desk.pet.force(State.STUDY)
    desk.window._play._next_break = 0
    for _ in range(50):
        desk.start()
        assert desk.pet.state is State.STUDY


def test_hiding_stops_it(desk):
    desk.start()
    desk.window.set_hidden_by_user(True)
    assert not desk.pet.hunting and desk.watched == [True, False]

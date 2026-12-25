"""Лисёнка берут, трясут, роняют, гладят и будят."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import random
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fox.core.balance import load_balance
from fox.core.character import Topic
from fox.core.items import ItemKind, Look
from fox.core.pet import Motion, Pet, State
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo
from fox.core.touch import shaking, stroking
from fox.ui import pet_window
from fox.ui.pet_window import PetWindow
from fox.ui.sprites import SPRITES_DIR, load_animations

FLOOR = Platform(FLOOR_ID, 0, 1920, 1032)
FORMS = [""] + [f"{skill}_{stage}" for skill in ("creativity", "health", "intellect", "order")
                for stage in (2, 3)]
ITEMS = load_balance().items
DRAWN = ("hang", "hang_dizzy", "fly", "shake", "dizzy", "petted", "grumble", "tail", "dig", "sneeze",
         "butterfly", "music")


def grounded(state=None):
    pet = Pet(500, FLOOR.y, rng=random.Random(1))
    pet.set_platforms([FLOOR])
    pet.update(0.01)
    if state:
        pet._enter(state)
    return pet


def run(pet, seconds):
    seen = []
    for _ in range(int(seconds * 30)):
        pet.update(1 / 30)
        if not seen or seen[-1] is not pet.state:
            seen.append(pet.state)
    return seen


def lift(pet, height):
    pet.grab()
    pet.drag_to(500, FLOOR.y - height)


# --- жесты ------------------------------------------------------------------


def feed(gesture, points, step=0.05):
    return [gesture.move(i * step, point, 96) for i, point in enumerate(points)]


def wave(turns, width, points=5):
    """Туда-сюда по горизонтали."""
    path = [0]
    for number in range(turns + 1):
        start, way = path[-1], 1 if number % 2 == 0 else -1
        path += [start + way * width * (i + 1) / points for i in range(points)]
    return [(x, 0) for x in path]


def test_stroking_needs_a_few_turns():
    assert not any(feed(stroking(), wave(0, 90)))  # пролетел мимо
    assert not any(feed(stroking(), wave(1, 90)))  # и вернулся
    assert any(feed(stroking(), wave(2, 40)))
    assert any(feed(stroking(), [(y, x) for x, y in wave(2, 40)]))  # сверху вниз тоже
    assert not any(feed(stroking(), wave(30, 5)))  # рука дрожит
    assert not any(feed(stroking(), wave(3, 60), step=0.7))  # слишком медленно
    assert not any(feed(stroking(), wave(3, 60, points=1), step=0.05))  # мелькнул


def test_shaking_needs_wide_and_fast_moves():
    assert any(feed(shaking(), wave(5, 80, points=3)))
    assert not any(feed(shaking(), wave(5, 20, points=3)))
    assert not any(feed(shaking(), wave(8, 300, points=10)))  # просто носят


# --- поведение --------------------------------------------------------------


def test_swings_behind_the_hand_and_then_forward():
    pet = grounded()
    lift(pet, 300)
    assert pet.state is State.HANG and pet.pose == 2
    poses = []
    for _ in range(12):
        pet.drag_to(pet.x + 14, pet.y)  # обычная скорость руки, около 400 пикселей в секунду
        pet.update(1 / 30)
        poses.append(pet.pose)
    assert min(poses) < 2 and pet.facing == 1
    after = []
    for _ in range(30 * 4):
        pet.update(1 / 30)
        after.append(pet.pose)
    assert max(after) > 2 and after[-1] == 2
    assert not pet.moving  # успокоился, и таймер снова редкий


def test_turns_after_the_hand():
    pet = grounded()
    lift(pet, 300)
    for _ in range(15):
        pet.drag_to(pet.x - 20, pet.y)
        pet.update(1 / 30)
        assert 0 <= pet.pose <= 4
    assert pet.facing == -1


def test_low_drop_just_stands_up_and_high_drop_flies():
    pet = grounded()
    lift(pet, 100)
    pet.release(96)
    assert State.FLY not in run(pet, 1) and pet.motion is Motion.GROUND
    pet = grounded()
    lift(pet, 600)
    pet.release(96)
    assert run(pet, 3)[:3] == [State.FLY, State.SHAKE, State.STAND]
    pet = grounded()
    lift(pet, 300)
    pet.release(192)  # крупный масштаб: для такого лисёнка это невысоко
    assert State.FLY not in run(pet, 1)


def test_ordinary_fall_is_not_a_flight():
    pet = Pet(500, 100, rng=random.Random(1))
    pet.set_platforms([FLOOR])
    assert State.FLY not in run(pet, 2)


def test_dizziness_passes_in_the_hand_and_on_the_floor():
    pet = grounded()
    assert not pet.shake()  # трясти можно только в руке
    lift(pet, 100)
    assert pet.shake() and not pet.shake()
    assert run(pet, 4) == [State.HANG_DIZZY, State.HANG]
    assert pet.shake()
    pet.release(96)
    seen = run(pet, 6)
    assert seen[1:4] == [State.DIZZY, State.SHAKE, State.STAND]


def test_stroking_lasts_while_he_is_stroked():
    pet = grounded()
    assert pet.stroke() is State.PETTED
    for _ in range(5):
        run(pet, 1)
        assert pet.stroke() is None and pet.state is State.PETTED
    run(pet, 2)
    assert pet.state is State.STAND


def test_waking():
    for wake in (lambda p: p.poke(), lambda p: p.stroke() is State.GRUMBLE):
        pet = grounded(State.SLEEP)
        assert wake(pet) and pet.state is State.GRUMBLE
        assert not pet.poke() and pet.stroke() is None
        assert run(pet, 3) == [State.GRUMBLE, State.SLEEP]
    pet = grounded(State.SLEEP)
    lift(pet, 600)
    pet.release(96)
    assert run(pet, 6) == [State.FLY, State.SHAKE, State.GRUMBLE, State.SLEEP]
    assert not grounded().poke()


@pytest.mark.parametrize("forced", [State.STUDY, State.SAD])
def test_returns_to_study_after_touches(forced):
    pet = grounded()
    pet.force(forced)
    pet.stroke()
    assert run(pet, 3) == [State.PETTED, forced]
    lift(pet, 600)
    pet.shake()
    pet.release(96)
    assert run(pet, 7)[-1] is forced


def test_other_events_do_not_cut_reactions():
    pet = grounded()
    pet.stroke()
    pet.yawn()
    assert not pet.stretch()
    pet.force(State.STUDY)
    assert pet.state is State.PETTED and run(pet, 3)[-1] is State.STUDY


def test_run_in_forgets_the_hand():
    pet = grounded(State.SLEEP)
    lift(pet, 600)
    pet.shake()
    pet.release(96)
    pet.run_in([FLOOR], 100, 1032, 1)
    assert pet.state is State.WALK
    assert State.DIZZY not in run(pet, 5)


# --- рисунки ----------------------------------------------------------------


@pytest.fixture(scope="module")
def qt():
    yield QApplication.instance() or QApplication([])


@pytest.mark.parametrize("form", FORMS)
def test_every_form_has_every_animation(qt, form):
    animations = load_animations(32, Look(form))
    assert set(animations) == {state.value for state in State}
    first = load_animations(32)
    for name, animation in animations.items():
        assert len(animation.right) == len(first[name].right)
        assert all(not frame.toImage().isNull() for frame in animation.right)
        assert len(animation.right) % animation.poses == 0


@pytest.mark.parametrize("item", ITEMS, ids=lambda item: item.id)
def test_every_item_is_visible_in_new_animations(qt, item):
    look = Look(**{item.kind.value: item.id})
    plain, dressed = load_animations(32), load_animations(32, look)
    for state in DRAWN:
        if item.kind is ItemKind.HOUSE and state != "grumble":
            continue  # домик стоит на земле и виден, только когда он спит
        for before, after in zip(plain[state].right, dressed[state].right):
            assert before.toImage() != after.toImage()


def test_heads_are_described_for_every_frame():
    meta = json.loads((SPRITES_DIR / "animations.json").read_text(encoding="utf-8"))
    for state in DRAWN:
        heads = meta["states"][state]["heads"]
        assert all(y >= 4 for _, y in heads)  # выше самая высокая шапка не поместится


# --- окно -------------------------------------------------------------------


MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")


@pytest.fixture
def desk(qt, monkeypatch):
    desk = SimpleNamespace(now=100.0, cursor=(0, 0), places={}, windows=[], touched=[], clicks=0)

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
    window = desk.window = PetWindow(Pet(500, 1032, rng=random.Random(1)))
    window.touched.connect(desk.touched.append)
    window.clicked.connect(lambda: setattr(desk, "clicks", desk.clicks + 1))
    window.start()

    def send(kind, x, y, button=Qt.MouseButton.LeftButton):
        desk.cursor = (x, y)
        buttons = Qt.MouseButton.NoButton if kind == "hover" else button
        kinds = {"press": QMouseEvent.Type.MouseButtonPress, "release": QMouseEvent.Type.MouseButtonRelease}
        event = QMouseEvent(kinds.get(kind, QMouseEvent.Type.MouseMove), QPointF(5, 5),
                            QPointF(x, y), button, buttons, Qt.KeyboardModifier.NoModifier)
        {"press": window.mousePressEvent, "release": window.mouseReleaseEvent}.get(
            kind, window.mouseMoveEvent)(event)

    def wait(seconds):
        for _ in range(round(seconds * 30)):
            desk.now += 1 / 30
            window._tick()

    def hover(points):
        for x, y in points:
            desk.now += 0.05
            send("hover", x, y)

    desk.send, desk.wait, desk.hover = send, wait, hover
    yield desk
    window.close()


def around(desk, turns=3, width=40):
    x = int(desk.window.pet.x) - 20
    return [(x + dx, 990) for dx, _ in wave(turns, width)]


def test_petting_in_the_window(desk):
    desk.hover(around(desk, turns=0, width=90))
    assert desk.touched == []
    desk.now += 5
    desk.hover(around(desk))
    assert desk.window.pet.state is State.PETTED and desk.touched == [Topic.PETTED]
    assert desk.clicks == 0


def test_click_opens_the_window_once(desk):
    desk.send("press", 500, 990)
    desk.send("release", 500, 990)
    assert desk.clicks == 1 and desk.touched == [] and desk.window.pet.state is State.HAPPY


def test_click_wakes_and_still_opens_the_window(desk):
    desk.window.pet._enter(State.SLEEP)
    desk.send("press", 500, 990)
    desk.send("release", 500, 990)
    assert desk.clicks == 1 and desk.touched == [Topic.WOKEN]
    assert desk.window.pet.state is State.GRUMBLE


def test_hand_holds_him_by_the_scruff(desk):
    desk.send("press", 520, 1000)
    desk.send("move", 700, 600)
    desk.wait(1)
    left, top = desk.places[int(desk.window.winId())]
    assert left == pytest.approx(700 - 48, abs=1) and top == pytest.approx(600 - 96 * 0.2, abs=1)
    desk.send("release", 700, 600)
    desk.wait(3)
    assert desk.touched == [Topic.HELD, Topic.LANDED] and desk.clicks == 0


def test_shaking_in_the_window(desk):
    desk.send("press", 500, 1000)
    for x, _ in wave(6, 90, points=3):
        desk.now += 0.03
        desk.send("move", 500 + x, 960)
        desk.window._tick()
    assert desk.window.pet.state is State.HANG_DIZZY
    assert desk.touched == [Topic.HELD, Topic.SHAKEN]
    desk.send("release", *desk.cursor)
    desk.wait(0.5)
    assert desk.window.pet.state is State.DIZZY


def test_carried_across_the_border_and_away_from_the_game(desk):
    desk.send("press", 500, 1000)
    for x in range(500, -500, -50):
        desk.now += 0.03
        desk.send("move", x, 500)
        desk.window._tick()
    desk.send("release", -480, 500)
    assert desk.window.pet.x < 0
    desk.wait(3)
    desk.windows = [WindowInfo(1, MAIN.bounds, has_caption=False)]
    desk.window.scan()
    desk.send("press", int(desk.window.pet.x), 1000)
    desk.send("move", 700, 500)
    desk.wait(1)
    desk.send("release", 700, 500)
    assert desk.window.pet.x <= -48 and desk.window.pet.state is State.WALK
    assert desk.window.isVisible()


def test_timer_is_slow_when_nobody_moves_him(desk):
    desk.send("press", 500, 1000)
    desk.send("move", 700, 600)
    desk.wait(5)
    assert desk.window._timer.interval() > 60
    desk.send("move", 760, 600)
    assert desk.window._timer.interval() <= pet_window.MOVE_MS

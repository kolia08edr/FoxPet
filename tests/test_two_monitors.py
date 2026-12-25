"""Окно лисёнка и облачко на двух мониторах, на одном из которых открывают игру."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from fox.app import FoxApp
from fox.core.pet import Motion, Pet, State
from fox.core.surfaces import Monitor, Rect, WindowInfo
from fox.ui import pet_window
from fox.ui.bubble import Bubble
from fox.ui.pet_window import HIDDEN_SCAN_MS, SCAN_MS, PetWindow

MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
GAME = WindowInfo(1, MAIN.bounds, has_caption=False)
VIDEO = WindowInfo(2, LEFT.bounds, has_caption=False)


@pytest.fixture
def desk(monkeypatch):
    QApplication.instance() or QApplication([])
    desk = SimpleNamespace(
        monitors=[MAIN, LEFT], windows=[], now=100.0, cursor=(0, 0), places={}, seen=[],
    )

    def window_rect(hwnd):
        left, top = desk.places.get(hwnd, (0, 0))
        return Rect(left, top, left + 96, top + 96)

    fake = pet_window.desktop
    monkeypatch.setattr(fake, "monitors", lambda: desk.monitors)
    monkeypatch.setattr(fake, "windows", lambda: desk.windows)
    monkeypatch.setattr(fake, "cursor_position", lambda: desk.cursor)
    monkeypatch.setattr(fake, "window_rect", window_rect)
    monkeypatch.setattr(
        fake, "move_window", lambda hwnd, x, y: desk.places.__setitem__(hwnd, (x, y))
    )
    monkeypatch.setattr(
        fake, "work_area", lambda x, y: next(m.work for m in (LEFT, MAIN) if x < m.bounds.right)
    )
    monkeypatch.setattr(pet_window, "time", SimpleNamespace(monotonic=lambda: desk.now))
    desk.window = PetWindow(Pet(500, 1032))
    desk.window.start()
    desk.window._timer.stop()

    def wait(seconds):
        for _ in range(round(seconds / 0.5)):
            desk.now += 0.5
            desk.window.scan()
            desk.window._timer.stop()

    desk.wait = wait
    yield desk
    desk.window.close()


def mouse(window, kind, cursor, desk):
    desk.cursor = cursor
    event = QMouseEvent(
        kind, QPointF(5, 5), QPointF(*cursor), Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
    )
    {
        QMouseEvent.Type.MouseButtonPress: window.mousePressEvent,
        QMouseEvent.Type.MouseMove: window.mouseMoveEvent,
        QMouseEvent.Type.MouseButtonRelease: window.mouseReleaseEvent,
    }[kind](event)


def drag(desk, x, y):
    start = int(desk.window.pet.x), int(desk.window.pet.y)
    mouse(desk.window, QMouseEvent.Type.MouseButtonPress, start, desk)
    mouse(desk.window, QMouseEvent.Type.MouseMove, (x, y), desk)


def drop(desk):
    mouse(desk.window, QMouseEvent.Type.MouseButtonRelease, desk.cursor, desk)
    desk.window._timer.stop()


def test_disappears_and_runs_in_on_the_free_monitor(desk):
    window = desk.window
    assert window.isVisible()
    desk.windows = [GAME]
    desk.wait(0.5)
    assert not window.isVisible() and window._scan_timer.interval() == SCAN_MS
    desk.wait(1.5)
    assert window.isVisible() and -400 < window.pet.x <= -48
    assert window.pet.facing == -1 and window.pet.state is State.WALK
    assert window.fullscreen_now() and window.can_tell()


def test_is_never_shown_over_the_game(desk):
    window, over = desk.window, []
    desk.windows = [GAME]
    show = window.show
    window.show = lambda: (over.append(desk.places[int(window.winId())][0] + 96 > 0), show())
    desk.wait(3)
    assert over == [False]


def test_blink_returns_him_to_the_same_place(desk):
    x = desk.window.pet.x
    desk.windows = [GAME]
    desk.wait(0.5)
    desk.windows = []
    desk.wait(0.5)
    assert desk.window.isVisible() and desk.window.pet.x == pytest.approx(x, abs=60)


def test_stays_where_he_was_when_the_game_is_on_the_other_monitor(desk):
    desk.windows = [VIDEO]
    x = desk.window.pet.x
    desk.wait(0.5)
    assert desk.window.isVisible() and desk.window.pet.x == pytest.approx(x, abs=60)
    assert all(p.left >= 48 for p in desk.window.pet.platforms)


def test_walks_everywhere_again_after_the_game(desk):
    desk.windows = [GAME]
    desk.wait(3)
    desk.windows = []
    desk.wait(1)
    assert max(p.right for p in desk.window.pet.platforms) == -48  # ещё ждёт
    x = desk.window.pet.x
    desk.wait(3)
    assert max(p.right for p in desk.window.pet.platforms) == 1920
    assert desk.window.pet.motion is Motion.GROUND and abs(desk.window.pet.x - x) < 700


def test_hides_when_both_are_busy_and_runs_to_the_first_free(desk):
    desk.windows = [GAME, VIDEO]
    desk.wait(3)
    assert not desk.window.isVisible() and not desk.window.can_tell()
    assert desk.window._scan_timer.interval() == HIDDEN_SCAN_MS
    desk.windows = [GAME]
    desk.wait(0.5)
    assert desk.window.isVisible() and desk.window.pet.x < 0


def test_free_monitor_unplugged_and_back(desk):
    desk.windows = [GAME]
    desk.wait(3)
    desk.monitors = [MAIN]
    desk.wait(0.5)
    assert not desk.window.isVisible()
    desk.monitors = [MAIN, LEFT]
    desk.wait(0.5)
    assert desk.window.isVisible() and desk.window.pet.x < 0


def test_cannot_be_left_on_the_busy_monitor(desk):
    desk.windows = [GAME]
    desk.wait(3)
    drag(desk, 700, 500)
    desk.wait(2)
    assert desk.window.isVisible() and desk.window.pet.motion is Motion.DRAG  # в руке можно
    drop(desk)
    assert desk.window.isVisible() and desk.window.pet.x <= -48
    assert desk.places[int(desk.window.winId())][0] + 96 <= 0


def test_can_be_put_on_a_monitor_that_has_just_been_released(desk):
    desk.windows = [GAME]
    desk.wait(3)
    desk.windows = []
    desk.wait(0.5)
    drag(desk, 700, 500)
    drop(desk)
    desk.wait(0.5)
    assert desk.window.pet.x == pytest.approx(700, abs=60)


def test_game_started_under_a_dragged_pet_takes_the_monitor(desk):
    drag(desk, 700, 500)
    desk.windows = [GAME]
    desk.wait(0.5)
    assert not desk.window.isVisible() and desk.window.pet.motion is not Motion.DRAG
    desk.wait(1.5)
    assert desk.window.isVisible() and desk.window.pet.x < 0


def test_hidden_by_tray_waits(desk):
    desk.windows = [GAME]
    desk.wait(3)
    desk.window.set_hidden_by_user(True)
    desk.wait(2)
    assert not desk.window.isVisible() and not desk.window.can_tell()
    desk.window.set_hidden_by_user(False)
    assert desk.window.isVisible() and desk.window.pet.x < 0


def test_does_not_catch_the_cursor_during_a_game(desk):
    desk.window._play = SimpleNamespace(wants=lambda *_: True, started=lambda *_: None)
    desk.windows = [VIDEO]
    desk.window.pet._enter(State.CATCH)
    desk.wait(1)
    assert desk.window.pet.state is not State.CATCH


# --- облачко и звук ---------------------------------------------------------


def test_message_moves_with_him_and_chatter_is_lost(desk):
    bubble = Bubble(desk.window)
    bubble.say("важное")
    bubble.say("второе")
    desk.windows = [GAME]
    desk.wait(0.5)
    assert not bubble.isVisible()
    bubble.chat("болтовня")
    assert not bubble.isVisible()
    desk.wait(1.5)
    assert bubble.isVisible() and bubble.text() == "важное"
    assert desk.places[int(bubble.winId())][0] + 96 <= 0
    bubble._next()
    assert bubble.text() == "второе"
    bubble._next()
    assert not bubble.isVisible()


def test_message_waits_for_the_end_of_the_game(desk):
    bubble = Bubble(desk.window)
    desk.windows = [GAME, VIDEO]
    desk.wait(2)
    bubble.say("важное")
    assert not bubble.isVisible()
    desk.windows = []
    desk.wait(0.5)
    assert bubble.isVisible() and bubble.text() == "важное"


def test_hiding_by_tray_forgets_messages(desk):
    bubble = Bubble(desk.window)
    desk.windows = [GAME, VIDEO]
    desk.wait(2)
    bubble.say("важное")
    desk.window.set_hidden_by_user(True)
    desk.windows = []
    desk.window.set_hidden_by_user(False)
    assert desk.window.isVisible() and not bubble.isVisible()


def test_messages_are_silent_while_a_game_is_open(desk, monkeypatch):
    played, said = [], []
    monkeypatch.setattr("fox.app.sound.play", played.append)
    app = SimpleNamespace(
        pet=desk.window.pet, pet_window=desk.window,
        bubble=SimpleNamespace(say=said.append),
        character=SimpleNamespace(quiet=lambda: None),
        reminders=SimpleNamespace(preferences=SimpleNamespace(sounds=True)),
    )
    app._play = lambda name: FoxApp._play(app, name)
    desk.windows = [VIDEO]
    FoxApp._celebrate(app, "уровень", "level")
    FoxApp._remind(app, "перерыв")
    assert said == ["уровень", "перерыв"] and played == []
    desk.windows = []
    FoxApp._remind(app, "итог дня")
    assert played == ["reminder"]


def test_bell_is_silent_during_focus_and_games(desk, monkeypatch):
    rung = []
    monkeypatch.setattr("fox.app.sound.play_if_silent", rung.append)
    app = SimpleNamespace(
        pet_window=desk.window, focus=SimpleNamespace(active=False),
        reminders=SimpleNamespace(preferences=SimpleNamespace(sounds=True)),
    )
    app._play = lambda *args: FoxApp._play(app, *args)
    app.focus.active = True
    FoxApp._jingle(app)
    app.focus.active, desk.windows = False, [VIDEO]
    FoxApp._jingle(app)
    desk.windows, app.reminders.preferences.sounds = [], False
    FoxApp._jingle(app)
    assert rung == []
    app.reminders.preferences.sounds = True
    FoxApp._jingle(app)
    assert rung == ["bell"]
    desk.window.set_hidden_by_user(True)
    FoxApp._jingle(app)
    assert rung == ["bell"]

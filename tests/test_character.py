"""Характер: утро и ночь, реплики, игра с курсором, скрытый питомец и полный экран."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import random
from dataclasses import replace
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from fox.character_service import CharacterService
from fox.core.balance import BALANCE_PATH, BalanceError, load_balance
from fox.core.categories import Category
from fox.core.character import REMARKS, CursorPlay, Remarks, Topic, in_hours, stretch_due
from fox.core.pet import Motion, Pet, State
from fox.core.reminders import Preferences
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo
from fox.core.tracker import Observation, Status
from fox.storage.database import Database
from fox.ui import pet_window
from fox.ui.bubble import Bubble
from fox.ui.pet_window import HIDDEN_SCAN_MS, SCAN_MS, PetWindow

RULE = load_balance().character
DAY = datetime(2026, 12, 28, 15)
NIGHT = datetime(2026, 12, 28, 23, 30)
FLOOR = Platform(FLOOR_ID, 0, 1920, 1032)


# --- часы -------------------------------------------------------------------


@pytest.mark.parametrize("hour, first, last, inside", [
    (5, 5, 12, True), (12, 5, 12, False), (23, 23, 5, True), (2, 23, 5, True), (5, 23, 5, False),
])
def test_in_hours(hour, first, last, inside):
    assert in_hours(datetime(2026, 12, 28, hour), first, last) is inside


def test_stretch_is_once_a_day_and_only_in_the_morning():
    morning = datetime(2026, 12, 28, 8)
    assert stretch_due(morning, RULE, None)
    assert stretch_due(morning, RULE, date(2026, 12, 27))
    assert not stretch_due(morning, RULE, morning.date())
    assert not stretch_due(DAY, RULE, None)


@pytest.mark.parametrize("old, new", [
    ("night_from = 23 ", "night_from = 25 "), ("cursor_chance = 0.05", "cursor_chance = 5"),
])
def test_mistakes_in_balance(tmp_path, old, new):
    text = BALANCE_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "balance.toml"
    path.write_text(text.replace(old, new), encoding="utf-8")
    with pytest.raises(BalanceError, match="character"):
        load_balance(path)


# --- реплики ----------------------------------------------------------------


class Talk:
    def __init__(self, now=DAY, rule=RULE):
        self.now = now
        self.remarks = Remarks(rule, random.Random(1))
        self.said = []  # (минута, тема, реплика)
        self._start = now

    def spend(self, minutes, category, listen=True):
        for _ in range(int(minutes * 20)):
            self.now += timedelta(seconds=3)
            self.remarks.observe(self.now, category)
            if listen and (picked := self.remarks.pick(self.now)):
                self.said.append(((self.now - self._start).total_seconds() / 60, *picked))
        return [topic for _, topic, _ in self.said]


def test_study_remarks_are_rare():
    talk = Talk()
    assert talk.spend(1.9, Category.STUDY) == []
    talk.spend(300, Category.STUDY)
    minutes = [minute for minute, _, _ in talk.said]
    assert len(minutes) == 3
    assert all(b - a >= RULE.same_topic_pause_minutes for a, b in zip(minutes, minutes[1:]))


def test_other_activities_are_not_discussed():
    talk = Talk()
    for category in (Category.REST, Category.ORDER, Category.OTHER, None):
        assert talk.spend(60, category) == []


def test_game_is_discussed_once_and_only_after_it():
    talk = Talk()
    assert talk.spend(60, Category.GAMES) == []
    assert talk.spend(0.4, Category.OTHER) == []  # возможно, просто переключил окно
    assert talk.spend(200, Category.OTHER) == [Topic.GAMES]


def test_old_game_is_forgotten():
    talk = Talk()
    talk.spend(30, Category.GAMES, listen=False)
    talk.spend(11, Category.OTHER, listen=False)
    assert talk.spend(30, Category.OTHER) == []


def test_night_goes_first_and_pause_is_common():
    talk = Talk(NIGHT)
    talk.spend(60, Category.STUDY)
    assert [topic for _, topic, _ in talk.said] == [Topic.NIGHT, Topic.STUDY]
    assert talk.said[1][0] - talk.said[0][0] >= RULE.remark_pause_minutes


def test_silence_after_important_message():
    talk = Talk()
    talk.spend(3, Category.STUDY, listen=False)
    talk.remarks.quiet(talk.now)
    assert talk.spend(RULE.quiet_minutes - 0.1, Category.STUDY) == []
    assert talk.spend(0.2, Category.STUDY) == [Topic.STUDY]


def test_all_remarks_sound_before_any_repeats():
    talk = Talk(rule=replace(RULE, remark_pause_minutes=1, same_topic_pause_minutes=1))
    talk.spend(60, Category.STUDY)
    texts = [text for _, _, text in talk.said]
    count = len(REMARKS[Topic.STUDY])
    assert set(texts[:count]) == set(REMARKS[Topic.STUDY])
    assert all(a != b for a, b in zip(texts, texts[1:]))


# --- служба -----------------------------------------------------------------


class Activity(QObject):
    observed = Signal(object)
    idle = 0


class World:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 8)
        self.db = Database(":memory:")
        self.activity = Activity()
        self.focus = SimpleNamespace(active=False)
        self.reminders = SimpleNamespace(preferences=Preferences())
        self.visible = self.on_ground = True
        self.stretches = 0
        self.said = []
        self.restart()

    def restart(self):
        self.activity.observed.disconnect() if self.said or self.stretches else None
        self.service = CharacterService(
            self.activity, self.focus, self.reminders, self.db, RULE,
            lambda: self.visible, self._stretch, lambda: self.now, random.Random(1),
        )
        self.service.remarked.connect(lambda topic, text: self.said.append(topic))

    def _stretch(self):
        self.stretches += self.on_ground
        return self.on_ground

    def spend(self, minutes, category=Category.STUDY, status=Status.COUNTING):
        for _ in range(int(minutes * 20)):
            self.now += timedelta(seconds=3)
            self.activity.observed.emit(Observation(status, "a.exe", category))


@pytest.fixture
def world():
    QApplication.instance() or QApplication([])
    world = World()
    yield world
    world.db.close()


def test_stretches_at_first_activity_and_remembers(world):
    world.activity.idle = 600
    world.spend(1)
    assert world.stretches == 0  # человека ещё нет
    world.activity.idle = 0
    world.on_ground = False
    world.spend(0.1)
    world.on_ground = True
    world.spend(1)
    assert world.stretches == 1
    world.restart()
    world.spend(1)
    assert world.stretches == 1
    world.now += timedelta(days=1)
    world.spend(1)
    assert world.stretches == 2


@pytest.mark.parametrize("obstacle", ["focus", "hidden", "off", "paused", "away"])
def test_when_remarks_are_silent(world, obstacle):
    world.now = DAY
    status = Status.PAUSED if obstacle == "paused" else Status.COUNTING
    world.focus.active = obstacle == "focus"
    world.visible = obstacle != "hidden"
    world.reminders.preferences = Preferences(remarks=obstacle != "off")
    world.activity.idle = 100 if obstacle == "away" else 0
    world.spend(10, status=status)
    assert world.said == []
    world.focus.active, world.visible, world.activity.idle = False, True, 0
    world.reminders.preferences = Preferences()
    world.spend(3)
    assert world.said == [Topic.STUDY]


def test_fullscreen_game_is_discussed_after_exit(world):
    world.now = DAY
    world.visible = False
    world.spend(30, Category.GAMES)
    world.visible = True
    world.spend(1, Category.OTHER)
    assert world.said == [Topic.GAMES]


def test_old_preferences_get_remarks(world):
    world.db._save_setting("preferences", {"sounds": False})
    assert world.db.preferences() == Preferences(sounds=False, remarks=True)


# --- курсор -----------------------------------------------------------------


def test_cursor_must_move_nearby():
    play = CursorPlay(replace(RULE, cursor_chance=1))
    pet = (500, 1000)
    assert not play.wants(0, (700, 950), pet, 100)  # прошлого положения ещё нет
    assert not play.wants(1, (700, 950), pet, 100)
    assert play.wants(2, (710, 950), pet, 100)
    for cursor in ((510, 950), (1000, 950), (700, 700), (700, 1100)):  # на нём, далеко, выше, ниже
        assert not play.wants(3, cursor, pet, 100)
    play.started(10)
    assert not play.wants(11, (700, 950), pet, 100)
    assert play.wants(10 + RULE.cursor_pause_minutes * 60, (710, 950), pet, 100)


def grounded(x=500):
    pet = Pet(x, FLOOR.y, rng=random.Random(1))
    pet.set_platforms([FLOOR])
    pet.update(0.01)
    return pet


def run(pet, seconds):
    for _ in range(int(seconds * 30)):
        pet.update(1 / 30)


@pytest.mark.parametrize("cursor, stop", [(700, 640), (300, 360), (530, 500)])
def test_chases_but_never_gets_under_the_cursor(cursor, stop):
    pet = grounded()
    assert pet.play(cursor, 60)
    run(pet, 2)
    assert pet.state is State.CATCH and pet.x == pytest.approx(stop)
    assert pet.facing == (1 if cursor > 500 else -1)
    run(pet, 1.5)
    assert pet.state is not State.CATCH


def test_chase_stays_on_the_surface():
    pet = grounded(1850)
    pet.play(2500, 60)
    run(pet, 2)
    assert pet.motion is Motion.GROUND and pet.x <= FLOOR.right


def test_does_not_play_when_busy():
    pet = grounded()
    pet.force(State.STUDY)
    assert not pet.play(700, 60)
    pet.force(None)
    pet._enter(State.SLEEP)
    assert not pet.play(700, 60)
    pet.grab()
    assert not pet.play(700, 60) and not pet.stretch()


def test_focus_interrupts_the_play_and_stretch_returns_to_study():
    pet = grounded()
    pet.play(700, 60)
    pet.force(State.STUDY)
    assert pet.state is State.STUDY
    assert pet.stretch()
    run(pet, 3)
    assert pet.state is State.STUDY


def test_night_yawn_does_not_break_forced_state():
    pet = grounded()
    pet.yawn()
    assert pet.state is State.YAWN
    pet.force(State.SAD)
    pet.yawn()
    assert pet.state is State.SAD


# --- окно и облачко ---------------------------------------------------------


@pytest.fixture
def screen(monkeypatch):
    """Рабочий стол, на котором можно открыть полноэкранную игру."""
    QApplication.instance() or QApplication([])
    full = Rect(0, 0, 1920, 1080)
    screen = SimpleNamespace(windows=[], game=WindowInfo(1, full, False, False))
    monkeypatch.setattr(pet_window.desktop, "monitors",
                        lambda: [Monitor(full, Rect(0, 0, 1920, 1032))])
    monkeypatch.setattr(pet_window.desktop, "windows", lambda: screen.windows)
    monkeypatch.setattr(pet_window.desktop, "window_rect", lambda hwnd: Rect(0, 0, 96, 96))
    monkeypatch.setattr(pet_window.desktop, "move_window", lambda *_: None)
    monkeypatch.setattr(pet_window.desktop, "work_area", lambda *_: full)
    return screen


def test_hidden_pet_still_notices_fullscreen(screen):
    window = PetWindow(Pet(500, 100))
    window.start()
    window.set_hidden_by_user(True)
    assert window._scan_timer.isActive() and window._scan_timer.interval() == HIDDEN_SCAN_MS
    screen.windows = [screen.game]
    window.scan()
    assert window.hidden_by_fullscreen
    screen.windows = []
    assert not window.fullscreen_now() and not window.isVisible()
    screen.windows = [screen.game]
    assert window.fullscreen_now()
    window.set_hidden_by_user(False)
    assert not window.isVisible()  # игра ещё открыта
    screen.windows = []
    window.scan()
    assert window.isVisible() and window._scan_timer.interval() == SCAN_MS
    window.close()


def test_important_message_replaces_chatter(screen):
    window = PetWindow(Pet(500, 100))
    window.start()
    bubble = Bubble(window)
    bubble.chat("болтовня")
    bubble.say("важное")
    assert bubble.text() == "важное"
    bubble.chat("болтовня")
    bubble.say("второе важное")
    assert bubble.text() == "важное"  # важные друг друга ждут, болтовня пропала
    bubble._next()
    assert bubble.text() == "второе важное"
    bubble._next()
    assert not bubble.isVisible()
    window.close()

"""Сценка на вкладке «Герой»: кто в ней стоит, что подписано и когда она рисует."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from fox.app import FoxApp
from fox.core import i18n
from fox.core.balance import load_balance
from fox.core.items import Look
from fox.core.pet import Motion, State
from fox.core.phrases import load_phrases
from fox.core.scene import DOINGS, HELD, STROLL, Actor, Stroll, places
from fox.core.species import load_species
from fox.core.trips import Length
from fox.storage.database import Database

BALANCE, KINDS = load_balance(), load_species()
PHRASES = {kind.id: load_phrases(species=kind, kinds=KINDS) for kind in KINDS}


@pytest.fixture
def app(tmp_path, monkeypatch):
    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr("fox.app.sound.play", lambda name: None)
    db = Database(tmp_path / "fox.db", "fox", "ru")
    db.add_coins(9999)
    db.close()
    app = FoxApp(qt, tmp_path, BALANCE, KINDS, PHRASES)
    yield app
    app.main_window.close()
    app.close()
    for window in (app.pet_window, app.friend_window):
        window.close()
    i18n.use("ru")


def scene(app):
    app.main_window.show()
    QApplication.processEvents()
    found = app.main_window.hero_tab.scene
    found.refresh()
    return found


def doing(pet, state):
    """Питомец уже на полу и занят делом."""
    pet.motion = Motion.GROUND
    pet.force(state)


def titles(app):
    return [actor.caption for actor in scene(app).actors]


@pytest.mark.parametrize("language", i18n.languages())
def test_every_state_has_a_caption(language):
    i18n.use(language)
    try:
        for state in State:
            caption = Actor("Лис", Look(), state).caption
            assert caption.startswith("Лис") and "{" not in caption and "scene." not in caption
    finally:
        i18n.use("ru")


def test_captions():
    look = Look()
    assert Actor("Панда", look, State.SLEEP).caption == "Панда спит"
    assert Actor("Панда", look, State.STUDY).caption == "Панда читает"
    assert Actor("Панда", look).caption == "Панда"
    assert Actor("Лисёнок", look, State.SLEEP, away=True).caption == "Лисёнок в походе"


def test_held_pet_just_stands():
    for state in HELD:
        actor = Actor("Лис", Look(), state)
        assert actor.shown is State.STAND and actor.caption == "Лис" and state not in DOINGS


def test_places():
    assert places(1, 700) == [350]
    left, right = places(2, 700)
    assert left + right == 700 and right - left >= 128 + 2 * STROLL  # не заденут друг друга


def test_stroll_stays_near_its_place():
    walk, seen = Stroll(), []
    for _ in range(100):
        walk.step()
        seen.append(walk.offset)
    assert max(seen) == STROLL and min(seen) == -STROLL
    assert all(abs(a - b) == 4 for a, b in zip(seen, seen[1:]))


def test_who_is_in_the_scene(app):
    doing(app.pet, State.STUDY)
    assert titles(app) == ["Лисёнок читает"]
    app.game.choose_second(KINDS[1])
    doing(app.friend, State.SLEEP)
    both = titles(app)
    assert both == ["Лисёнок читает", f"{KINDS[1].title} спит"]


def test_pet_on_a_trip_leaves_a_caption(app):
    app.game.choose_second(KINDS[1])
    doing(app.friend, State.SLEEP)
    app.trips.start(Length.SHORT)
    assert titles(app)[0] == "Лисёнок в походе" and len(titles(app)) == 2
    assert app.main_window.grab().width() > 0


def test_hidden_pets_are_not_in_the_scene(app):
    app.game.choose_second(KINDS[1])
    doing(app.friend, State.SLEEP)
    app.pet_window.hidden_by_user = True
    assert titles(app) == [f"{KINDS[1].title} спит"]
    app.friend_window.hidden_by_user = True
    assert titles(app) == []
    assert app.main_window.grab().width() > 0


def test_scene_rests_when_nobody_sees_it(app):
    timer = app.main_window.hero_tab.scene._timer
    assert not timer.isActive()
    found = scene(app)
    assert timer.isActive()
    app.main_window.setCurrentIndex(1)
    assert not timer.isActive() and not found._strips
    app.main_window.setCurrentIndex(0)
    assert timer.isActive()
    app.main_window.showMinimized()
    found._tick()
    timer.stop()
    found._tick()
    assert not timer.isActive()
    app.main_window.showNormal()
    QApplication.processEvents()
    assert timer.isActive()
    app.main_window.close()
    assert not timer.isActive()

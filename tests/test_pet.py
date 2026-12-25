import random

import pytest

from fox.core.pet import Motion, Pet, State
from fox.core.surfaces import FLOOR_ID, Platform

FLOOR = Platform(FLOOR_ID, 0, 1920, 1032)
SHELF = Platform(7, 400, 900, 600)


def run(pet, seconds, dt=1 / 30):
    for _ in range(int(seconds / dt)):
        pet.update(dt)


def grounded(x=500, platforms=(FLOOR,), on=FLOOR, seed=1):
    pet = Pet(x, on.y, rng=random.Random(seed))
    pet.set_platforms(platforms)
    pet.update(0.01)
    assert pet.motion is Motion.GROUND and pet.platform == on
    return pet


def test_falls_on_nearest_surface():
    pet = Pet(500, 100)
    pet.set_platforms([FLOOR, SHELF])
    run(pet, 3)
    assert (pet.platform, pet.y) == (SHELF, 600)


def test_fast_fall_does_not_skip_surface():
    pet = Pet(500, 100)
    pet.set_platforms([FLOOR, SHELF])
    pet.update(1.0)
    assert pet.platform == SHELF


@pytest.mark.parametrize("x, y, expected_x", [(500, 1070, 500), (-300, 200, 0), (2500, 200, 1920)])
def test_dropped_outside_returns_to_floor(x, y, expected_x):
    pet = grounded()
    pet.grab()
    pet.drag_to(x, y)
    pet.release()
    run(pet, 3)
    assert (pet.platform, pet.y) == (FLOOR, 1032)
    assert abs(pet.x - expected_x) <= pet.config.walk_speed * 3


def test_dragging_ignores_time_and_gravity():
    pet = grounded()
    pet.grab()
    pet.drag_to(300, 200)
    run(pet, 5)
    assert (pet.x, pet.y, pet.motion) == (300, 200, Motion.DRAG)


def test_rides_moving_window():
    pet = grounded(x=500, platforms=(FLOOR, SHELF), on=SHELF)
    pet.set_platforms([FLOOR, Platform(7, 500, 1000, 550)])
    assert (pet.x, pet.y, pet.motion) == (600, 550, Motion.GROUND)


def test_falls_when_window_closes():
    pet = grounded(x=500, platforms=(FLOOR, SHELF), on=SHELF)
    pet.set_platforms([FLOOR])
    assert pet.motion is Motion.FALL
    run(pet, 2)
    assert pet.platform == FLOOR


def test_survives_missing_surfaces():
    pet = grounded()
    pet.set_platforms([])
    run(pet, 1)
    pet.set_platforms([FLOOR])
    run(pet, 1)
    assert pet.platform == FLOOR


def test_jump_lands_exactly_on_target():
    pet = grounded(x=200, platforms=(FLOOR, SHELF))
    assert pet._try_jump()
    run(pet, 2)
    assert (pet.platform, pet.y) == (SHELF, 600)
    assert SHELF.holds(pet.x)


def test_too_high_window_is_not_a_target():
    pet = grounded(platforms=(FLOOR, Platform(7, 400, 900, 100)))
    assert not pet._try_jump()


def test_jump_is_cancelled_when_target_disappears():
    pet = grounded(x=200, platforms=(FLOOR, SHELF))
    pet._try_jump()
    pet.update(0.1)
    pet.set_platforms([FLOOR])
    assert pet.motion is Motion.FALL


def test_yawns_before_sleep():
    pet = grounded()
    pet._enter(State.YAWN)
    run(pet, pet.config.yawn_time + 0.1)
    assert pet.state is State.SLEEP


def test_cheer_ends_by_itself():
    pet = grounded()
    pet.cheer()
    assert pet.state is State.HAPPY
    run(pet, pet.config.happy_time + 0.1)
    assert pet.state is State.STAND


@pytest.mark.parametrize("state", [State.STUDY, State.SAD])
def test_forced_state_holds_and_survives_drag(state):
    pet = grounded()
    pet.force(state)
    run(pet, 60)
    assert pet.state is state
    pet.grab()
    pet.drag_to(300, 300)
    pet.release()
    run(pet, 3)
    assert pet.state is state
    pet.force(None)
    assert pet.state is State.STAND


@pytest.mark.parametrize("seed", range(8))
def test_long_life_stays_on_surfaces(seed):
    pet = grounded(platforms=(FLOOR, SHELF), seed=seed)
    seen = set()
    for _ in range(30 * 60 * 20):
        pet.update(1 / 30)
        seen.add(pet.state)
        assert 0 <= pet.x <= 1920 and pet.y <= 1032
        if pet.motion is Motion.GROUND:
            assert pet.platform.holds(pet.x) and pet.y == pet.platform.y
    assert {State.STAND, State.WALK, State.YAWN, State.SLEEP} <= seen

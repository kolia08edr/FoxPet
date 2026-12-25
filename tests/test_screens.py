import random

import pytest

from fox.core.pet import Motion, Pet, State
from fox.core.screens import FREE_DELAY, MOVE_DELAY, Action, ScreenWatch
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo, build_platforms

SIZE = 96
MAIN = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "main")
LEFT = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
RIGHT = Monitor(Rect(1920, 0, 4480, 1440), Rect(1920, 0, 4480, 1380), "right", 1.5)
ABOVE = Monitor(Rect(0, -1080, 1920, 0), Rect(0, -1080, 1920, 0), "above")


def game(monitor, id=1):
    return WindowInfo(id, monitor.bounds, has_caption=False)


def settled(monitors, windows, x, y=1032):
    """Картина после того, как полный экран продержался достаточно."""
    watch = ScreenWatch()
    watch.update(monitors, windows, x, y, 0)
    return watch.update(monitors, windows, x, y, MOVE_DELAY)


def test_moves_only_after_the_delay():
    watch = ScreenWatch()
    look = lambda now: watch.update((MAIN, LEFT), [game(MAIN)], 500, 1032, now).action
    assert look(0) is Action.WAIT and look(MOVE_DELAY - 0.1) is Action.WAIT
    assert look(MOVE_DELAY) is Action.MOVE


def test_stays_on_the_free_monitor_and_does_not_enter_the_busy_one():
    view = settled((MAIN, LEFT), [game(MAIN)], -500)
    assert view.action is Action.STAY and view.allowed == (LEFT,)
    # Не ближе половины роста к игре, но до внешнего края — как обычно.
    assert view.places(SIZE)[0].work == Rect(-1920, 0, -48, 1032)


@pytest.mark.parametrize("monitors, busy", [
    ((MAIN,), (MAIN,)), ((MAIN, LEFT), (MAIN, LEFT)),
])
def test_hides_when_every_monitor_is_busy(monitors, busy):
    windows = [game(m, i) for i, m in enumerate(busy, 1)]
    assert settled(monitors, windows, 500).action is Action.HIDE


def test_window_over_both_monitors_occupies_both():
    wide = WindowInfo(1, Rect(-1920, 0, 1920, 1080), has_caption=False)
    assert settled((MAIN, LEFT), [wide], 500).action is Action.HIDE


def test_single_monitor_is_free_at_once():
    watch = ScreenWatch()
    for now in (0, 5):
        watch.update((MAIN,), [game(MAIN)], 500, 1032, now)
    assert watch.update((MAIN,), [], 500, 1032, 5.1).action is Action.STAY


def test_released_monitor_opens_after_a_pause():
    watch = ScreenWatch()
    look = lambda windows, now: watch.update((MAIN, LEFT), windows, -500, 1032, now).allowed
    look([game(MAIN)], 0)
    look([game(MAIN)], 10)
    assert look([], 10.5) == (LEFT,)
    assert look([game(MAIN)], 11) == (LEFT,)  # Alt+Tab туда и обратно
    assert look([], 11 + FREE_DELAY - 0.1) == (LEFT,)
    assert look([], 11 + FREE_DELAY) == (MAIN, LEFT)


def test_short_blink_does_not_close_the_monitor():
    watch = ScreenWatch()
    watch.update((MAIN, LEFT), [game(MAIN)], 500, 1032, 0)
    view = watch.update((MAIN, LEFT), [], 500, 1032, 0.5)
    assert view.action is Action.STAY and view.allowed == (MAIN, LEFT)


def test_flickering_start_of_a_game_counts_as_one():
    watch = ScreenWatch()
    look = lambda windows, now: watch.update((MAIN, LEFT), windows, 500, 1032, now).action
    look([game(MAIN)], 0)
    look([], 0.5)
    assert look([game(MAIN)], MOVE_DELAY) is Action.MOVE


def test_change_of_resolution_is_the_same_monitor():
    watch = ScreenWatch()
    watch.update((MAIN, LEFT), [game(MAIN)], 500, 1032, 0)
    small = Monitor(Rect(0, 0, 1280, 720), Rect(0, 0, 1280, 672), "main")
    view = watch.update((small, LEFT), [game(small)], 500, 1032, MOVE_DELAY)
    assert view.action is Action.MOVE and view.allowed == (LEFT,)


def test_unplugged_monitor():
    # Стоял на левом, его отключили, а на главном игра: места больше нет.
    watch = ScreenWatch()
    watch.update((MAIN, LEFT), [game(MAIN)], -500, 1032, 0)
    assert watch.update((MAIN,), [game(MAIN)], -500, 1032, 5).action is Action.HIDE
    assert watch.update((MAIN, LEFT), [game(MAIN)], -500, 1032, 9).action is Action.STAY
    assert watch.update((), [], -500, 1032, 10).action is Action.STAY


@pytest.mark.parametrize("busy, other, x, expected", [
    (MAIN, LEFT, 500, (-48, 1032, -1)),  # слева, отрицательные координаты
    (LEFT, MAIN, -500, (48, 1032, 1)),
    (MAIN, RIGHT, 500, (1992, 1380, 1)),  # другой размер и масштаб 150 %
    (RIGHT, MAIN, 3000, (1872, 1032, -1)),
    (MAIN, ABOVE, 300, (48, 0, 1)),  # один над другим: ближняя сторона
    (MAIN, ABOVE, 1700, (1872, 0, -1)),
])
def test_enters_from_the_edge_next_to_the_busy_monitor(busy, other, x, expected):
    view = settled((busy, other), [game(busy)], x, busy.work.bottom)
    entry = view.entry(x, SIZE)
    assert (entry.x, entry.y, entry.facing) == expected


def test_chooses_the_nearest_free_monitor():
    far = Monitor(Rect(4480, 0, 6400, 1080), Rect(4480, 0, 6400, 1032), "far")
    view = settled((far, LEFT, MAIN, RIGHT), [game(LEFT)], -500)
    assert view.entry(-500, SIZE).x == 48


def test_headroom_follows_the_scale():
    assert settled((MAIN, RIGHT), [game(MAIN)], 500).headroom(SIZE) == 144


# --- лисёнок ----------------------------------------------------------------


def walk(pet, seconds, dt=1 / 30):
    for _ in range(int(seconds / dt)):
        pet.update(dt)


def test_runs_in_and_calms_down():
    pet = Pet(500, 1032, rng=random.Random(1))
    floor = Platform(FLOOR_ID, -1920, -48, 1032)
    pet.run_in([floor], -48, 1032, -1)
    assert (pet.x, pet.facing, pet.motion, pet.state) == (-48, -1, Motion.GROUND, State.WALK)
    walk(pet, 1)
    assert pet.x == pytest.approx(-248, abs=8)
    walk(pet, 1)
    assert pet.state is State.STAND


def test_studying_pet_runs_in_and_keeps_studying():
    pet = Pet(500, 1032)
    pet.force(State.STUDY)
    pet.run_in([Platform(FLOOR_ID, -1920, -48, 1032)], -48, 1032, -1)
    walk(pet, 2)
    assert pet.state is State.STUDY


def test_opened_monitor_does_not_disturb_him():
    pet = Pet(-500, 1032, rng=random.Random(1))
    pet.run_in([Platform(FLOOR_ID, -1920, -48, 1032)], -500, 1032, 1)
    before = pet.x, pet.y, pet.state
    pet.set_platforms([Platform(FLOOR_ID, -1920, 1920, 1032)])
    assert (pet.x, pet.y, pet.state) == before and pet.motion is Motion.GROUND


def test_floor_of_the_upper_monitor_does_not_pull_him_up():
    pet = Pet(500, 1032)
    pet.run_in([Platform(FLOOR_ID, 0, 1920, 1032)], 500, 1032, 1)
    pet.set_platforms([Platform(FLOOR_ID, 0, 1900, 0), Platform(FLOOR_ID, 0, 1900, 1032)])
    assert (pet.y, pet.motion) == (1032, Motion.GROUND)


def test_visits_monitors_with_floors_at_different_heights():
    pet = Pet(1500, 1032, rng=random.Random(3))
    pet.set_platforms(build_platforms((MAIN, RIGHT), [], SIZE, 100))
    seen = set()
    for _ in range(30 * 60 * 60):
        pet.update(1 / 30)
        if pet.motion is Motion.GROUND:
            seen.add(pet.y)
    assert seen == {1032.0, 1380.0}


@pytest.mark.parametrize("seed", range(4))
def test_long_life_next_to_a_game_never_covers_it(seed):
    window = WindowInfo(5, Rect(-700, 300, 400, 900))
    view = settled((MAIN, LEFT), [game(MAIN), window], -500)
    pet = Pet(500, 1032, rng=random.Random(seed))
    entry = view.entry(500, SIZE)
    pet.run_in(
        build_platforms(view.places(SIZE), view.windows, SIZE, 100), entry.x, entry.y, entry.facing
    )
    for _ in range(30 * 60 * 20):
        pet.update(1 / 30)
        assert pet.x + SIZE / 2 <= 0

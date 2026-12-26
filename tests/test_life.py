"""Модель многих часов жизни: как часто каждый питомец чем занят. Без окон и ожидания."""

import random
from types import SimpleNamespace
from collections import Counter

import pytest

from fox.core.balance import load_balance
from fox.core.boredom import GAMES, Boredom
from fox.core.pet import Pet, State
from fox.core.screens import Action, ScreenWatch
from fox.core.sleep import Naps
from fox.core.species import load_species
from fox.core.surfaces import FLOOR_ID, Monitor, Platform, Rect, WindowInfo, build_platforms

HALF = 48
KINDS = load_species()
# Пол, широкое окно и окошко, на котором за бабочкой не побегать.
DESK = [Platform(FLOOR_ID, 0, 1920, 1032), Platform(7, 300, 1200, 500), Platform(8, 1350, 1470, 700)]


def beside_a_game():
    """Поверхности левого монитора, пока на правом игра. Одно окно тянется на оба монитора."""
    left = Monitor(Rect(-1920, 0, 0, 1080), Rect(-1920, 0, 0, 1032), "left")
    right = Monitor(Rect(0, 0, 1920, 1080), Rect(0, 0, 1920, 1032), "right")
    windows = [
        WindowInfo(1, right.bounds, has_caption=False),
        WindowInfo(2, Rect(-900, 500, 400, 900)),
        WindowInfo(3, Rect(-1500, 700, -1300, 1000)),
    ]
    watch = ScreenWatch()
    for now in (0, 2):
        view = watch.update([left, right], windows, -960, 1032, now)
    assert view.busy == (right,) and view.action is Action.STAY
    return build_platforms(view.places(2 * HALF), windows, view.headroom(2 * HALF), 120)


class Life:
    def __init__(self, kind, hours, night=False, study=False, focus=False, headphones=False,
                 desk=DESK, start=960):
        """Окно опрашивает питомца так же: занятия — раз в полсекунды, движение — чаще."""
        balance = load_balance()
        rng = random.Random(7)
        naps = Naps(balance.sleep, lambda: night, kind.drowsy)
        self.pet = pet = Pet(start, 1032, kind.motion, rng, naps)
        boredom = Boredom(balance.boredom, rng, kind.playful)
        pet.set_platforms(desk)
        pet.update(0.01)
        if study or focus:
            pet.force(State.STUDY)
        self.hours, self.started, self.seconds = hours, [], Counter()
        self.reach = SimpleNamespace(left=pet.x, right=pet.x)
        previous = pet.state
        for tick in range(hours * 7200):
            wanted = boredom.pick(tick / 2, pet, HALF, headphones, study and not focus)
            if wanted:
                assert pet.amuse(wanted, HALF)
            for _ in range(2 if pet.moving else 1):
                pet.update(0.25 if pet.moving else 0.5)
                if pet.state is not previous and pet.state in (*GAMES, State.MUSIC):
                    self.started.append((tick / 2, pet.state))
                previous = pet.state
                self.reach.left = min(self.reach.left, pet.x)
                self.reach.right = max(self.reach.right, pet.x)
            self.seconds[pet.state] += 0.5
        self.counts = Counter(state for _, state in self.started)

    @property
    def pause(self):
        """Сколько минут в среднем от занятия до занятия."""
        return self.hours * 60 / len(self.started)

    def share(self, state):
        return self.seconds[state] / (self.hours * 3600)


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_plays_often_and_everything_equally(kind):
    life = Life(kind, 20)
    assert 2 <= life.pause <= 4
    assert set(life.counts) == set(GAMES)
    average = len(life.started) / len(GAMES)
    assert all(0.8 * average <= life.counts[game] <= 1.25 * average for game in GAMES)
    assert life.share(State.SLEEP) < 0.2  # днём в основном бодрствует


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_leaves_the_book_now_and_then(kind):
    life = Life(kind, 40, study=True)
    assert 6 <= life.pause <= 10
    assert set(life.counts) == set(GAMES)
    average = len(life.started) / len(GAMES)
    assert all(0.75 * average <= life.counts[game] <= 1.3 * average for game in GAMES)
    assert life.share(State.STUDY) > 0.97  # отвлекается совсем ненадолго


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_never_leaves_the_book_in_focus_session(kind):
    life = Life(kind, 10, study=True, focus=True, headphones=True)
    assert life.started == [] and life.share(State.STUDY) == 1


@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_sleeps_much_more_at_night(kind):
    assert Life(kind, 10, night=True).share(State.SLEEP) > 0.6


@pytest.mark.parametrize("how", [{}, {"study": True}, {"night": True}, {"headphones": True}],
                         ids=lambda how: "".join(how) or "usual")
@pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
def test_plays_as_usual_beside_a_game(kind, how):
    usual = Life(kind, 20, **how)
    life = Life(kind, 20, desk=beside_a_game(), start=-960, **how)
    assert life.pause == pytest.approx(usual.pause, rel=0.15)
    assert set(life.counts) == set(usual.counts)
    average = sum(life.counts[game] for game in GAMES) / len(GAMES)
    assert all(0.65 * average <= life.counts[game] <= 1.4 * average for game in GAMES)
    assert life.share(State.SLEEP) == pytest.approx(usual.share(State.SLEEP), abs=0.05)
    assert life.reach.left >= -1920 and life.reach.right + HALF <= 0  # над игрой не был


def test_no_games_beside_a_game_in_focus_session():
    life = Life(KINDS[1], 5, focus=True, headphones=True, desk=beside_a_game(), start=-960)
    assert life.started == []


def test_kinds_differ():
    fox, cat, panda = (Life(kind, 20) for kind in KINDS)
    assert cat.pause < fox.pause < panda.pause
    assert cat.share(State.SLEEP) < fox.share(State.SLEEP) < panda.share(State.SLEEP)


def test_music_with_headphones():
    life = Life(KINDS[0], 10, headphones=True)
    assert life.counts[State.MUSIC] >= 40 and set(life.counts) == {*GAMES, State.MUSIC}


if __name__ == "__main__":  # таблица частот для глаз
    game = {"desk": beside_a_game(), "start": -960}
    for kind in KINDS:
        for name, how in (
            ("обычно", {}), ("ночь", {"night": True}), ("учёба", {"study": True}),
            ("рядом игра", game), ("рядом игра, ночь", {**game, "night": True}),
            ("рядом игра, учёба", {**game, "study": True}),
        ):
            life = Life(kind, 40, **how)
            print(kind.id, name, f"раз в {life.pause:.1f} мин,", f"сон {life.share(State.SLEEP):.0%},",
                  ", ".join(f"{game.value} {life.counts[game] / 40:.1f}/ч" for game in GAMES))

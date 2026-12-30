"""Кто стоит в сценке на вкладке «Герой» и чем занят. Без Qt."""

from dataclasses import dataclass

from fox.core.i18n import tr
from fox.core.items import Look
from fox.core.pet import State

# Что написать под питомцем. Для остальных состояний хватает имени.
DOINGS = {
    State.WALK: "walk", State.HIKE: "walk",
    State.SLEEP: "sleep",
    State.STUDY: "study",
    State.REST: "rest", State.LOUNGE: "rest",
    State.SAD: "sad",
    State.MUSIC: "music",
    State.CHEST: "chest", State.TREASURE: "chest",
    **dict.fromkeys((
        State.TAIL, State.DIG, State.BUTTERFLY, State.NOTICE, State.STALK, State.POISE,
        State.CATCH, State.PROUD, State.FLOP, State.WATCH,
    ), "play"),
}
HELD = {State.HANG, State.HANG_DIZZY, State.FLY}  # на руках и в воздухе: в сценке просто стоит
STEP = 4  # логических пикселей за кадр, то есть одна точка рисунка
STROLL = 44  # дальше от своего места не отходит


@dataclass(frozen=True)
class Actor:
    title: str
    look: Look
    state: State = State.STAND
    facing: int = 1
    pose: int = 0
    away: bool = False  # в походе: вместо него подпись

    @property
    def shown(self):
        """Состояние, рисунок которого виден в сценке."""
        return State.STAND if self.state in HELD else self.state

    @property
    def caption(self):
        doing = "away" if self.away else DOINGS.get(self.shown)
        return tr(f"scene.{doing}", title=self.title) if doing else self.title


def places(count, width):
    """Середины мест: один стоит в центре, двое — рядом, но не вплотную."""
    if count == 2:
        return [width * 0.3, width * 0.7]
    return [width * (index + 0.5) / count for index in range(count)]


class Stroll:
    """Спокойная прогулка туда и обратно возле своего места."""

    def __init__(self):
        self.offset = 0
        self.side = 1

    def step(self):
        if abs(self.offset + self.side * STEP) > STROLL:
            self.side = -self.side
        self.offset += self.side * STEP

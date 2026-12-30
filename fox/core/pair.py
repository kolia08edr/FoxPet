"""Два питомца вместе: чья очередь бодрствовать и как они встречаются. Без Qt и Windows."""

import random
from dataclasses import dataclass, field

from fox.core.checks import check_range
from fox.core.i18n import tr
from fox.core.pet import Motion, State

GREET, NAP, CHASE = "greet", "nap", "chase"
MEETINGS = (GREET, NAP, CHASE)
OTHERS = "others"  # встречи для пары, у которой нет своих
REPLIES = {"cat": State.STRETCH}  # как вид здоровается; остальные радуются
BESIDE = 1.05  # на каком расстоянии друг от друга стоят, в размерах питомца
RUN = 5  # на сколько размеров убегает, когда играют в догонялки
CHASE_SPEED = 170.0
MEETING_LIMIT = 25.0  # дольше встреча не длится
QUIET_AFTER = 60.0  # столько секунд после работы ещё не шумят
ROOM = 3.2  # меньше стольких размеров пола двоим не хватает


@dataclass(frozen=True)
class PairRule:
    turn_minutes: dict = field(default_factory=lambda: {"from": 3, "to": 7})
    meeting_minutes: dict = field(default_factory=lambda: {"from": 25, "to": 50})
    distance: float = 9
    manners: dict = field(default_factory=lambda: {OTHERS: {GREET: 1, NAP: 1, CHASE: 1}})

    def __post_init__(self):
        for name in ("turn_minutes", "meeting_minutes"):
            check_range("pair", name, getattr(self, name))
        for name, manner in self.manners.items():
            if unknown := set(manner) - set(MEETINGS):
                raise ValueError(tr("error.unknown_field", section=f"pair.{name}", name=min(unknown)))

    def manner(self, one, other):
        """Веса встреч для пары видов: в файле она записана как cat_fox, по алфавиту."""
        return self.manners.get("_".join(sorted((one, other)))) or self.manners.get(OTHERS, {})


class Pair:
    """Время — любые часы в секундах, идущие вперёд. step() зовут раз в полсекунды."""

    def __init__(self, rule, rng=None):
        self._rule = rule
        self._rng = rng or random.Random()
        self.awake = 0  # чья очередь: 0 или 1
        self._turn_until = self._meeting_at = None
        self._quiet_until = 0.0
        self._meeting = None  # (вид встречи, кто пришёл, до какого времени ждём, шаг)

    @property
    def meeting(self):
        return self._meeting[0] if self._meeting else None

    def step(self, seconds, pets, kinds, size, working=False, calm=False):
        """pets — [Pet, Pet], None вместо того, кого не видно; kinds — id их видов.

        size — рост питомца в пикселях; working — человек занят делом, calm — оба должны
        сидеть тихо: учёба, творчество или фокус-сессия.
        """
        if None in pets:
            self._alone(pets)
            return
        for pet, other in (pets, pets[::-1]):
            pet.neighbour, pet.space = other, size * 0.95
        if working or calm:
            self._quiet_until = seconds + QUIET_AFTER
        quiet = seconds < self._quiet_until
        if self._turn_until is None:
            self._turn_until = seconds + self._minutes(self._rule.turn_minutes)
            self._meeting_at = seconds + self._minutes(self._rule.meeting_minutes)
        if self._meeting:
            if quiet or not self._go_on(seconds, pets):
                self._part(seconds, pets)
        elif seconds >= self._turn_until and pets[self.awake].free:
            self.awake = 1 - self.awake
            self._turn_until = seconds + self._minutes(self._rule.turn_minutes)
        elif seconds >= self._meeting_at and not quiet:
            self._meet(seconds, pets, kinds, size)
        for index, pet in enumerate(pets):
            resting = calm or index != self.awake
            if pet.resting != resting:
                pet.set_resting(resting)

    def _alone(self, pets):
        self._meeting = None
        for index, pet in enumerate(pets):
            if pet is not None:
                self.awake = index
                pet.neighbour, pet.keep_off, pet.space = None, (), 0.0
                pet.set_resting(False)

    def _minutes(self, pause):
        if not pause["to"]:
            return float("inf")  # выключено в balance.toml
        return self._rng.uniform(pause["from"], pause["to"]) * 60

    # --- встречи ----------------------------------------------------------

    def _meet(self, seconds, pets, kinds, size):
        one, other = pets[self.awake], pets[1 - self.awake]
        near = abs(one.x - other.x) <= self._rule.distance * size
        together = one.platform is not None and one.platform == other.platform
        if not (one.free and other.free and near and together):
            return  # попробует, когда окажутся рядом
        weights = {name: w for name, w in self._rule.manner(*kinds).items() if w}
        room = one.platform.right - one.platform.left
        if room < (RUN + 4) * size:
            weights.pop(CHASE, None)
        if not weights:
            self._meeting_at = float("inf")
            return
        name = self._rng.choices(list(weights), list(weights.values()))[0]
        side = 1 if one.x > other.x else -1
        spot = other.x + side * BESIDE * size
        if not one.platform.left < spot < one.platform.right:
            side = -side
            spot = other.x + side * BESIDE * size
        speed = CHASE_SPEED if name == CHASE else None
        then = State.STAND if name != GREET else REPLIES.get(kinds[self.awake], State.HAPPY)
        if one.go_to(spot, then, speed):
            other.answer(State.STAND)
            self._replies = kinds
            self._size = size
            self._meeting = name, self.awake, seconds + MEETING_LIMIT, 0

    def _go_on(self, seconds, pets):
        """Следующий шаг встречи. False — она закончилась или её прервали."""
        name, index, limit, step = self._meeting
        one, other = pets[index], pets[1 - index]
        if seconds >= limit or Motion.GROUND not in (one.motion, other.motion):
            return False
        if one.motion is not other.motion or one.platform != other.platform:
            return False
        if one.on_errand or other.on_errand:
            return True
        if step == 0:
            if abs(one.x - other.x) > 2 * self._size:  # по дороге отвлекли
                return False
            if name == GREET:
                other.answer(REPLIES.get(self._replies[1 - index], State.HAPPY))
                return False
            if name == NAP:
                for pet in (one, other):
                    pet.answer(State.YAWN)
                return False
            return self._run(pets, limit)
        for pet in (one, other):
            pet.answer(State.HAPPY)
        return False

    def _run(self, pets, limit):
        """Догонялки: хозяин места убегает, гость бежит следом."""
        name, index, _, _ = self._meeting
        guest, host = pets[index], pets[1 - index]
        side = 1 if host.x > guest.x else -1
        floor, size = host.platform, self._size
        end = floor.right if side > 0 else floor.left
        if abs(end - host.x) < (RUN + 1) * size:  # за спиной край: бегут мимо гостя
            side = -side
        target = host.x + side * RUN * size
        if not host.go_to(target, State.STAND, CHASE_SPEED):
            return False
        guest.go_to(target - side * BESIDE * size, State.STAND, CHASE_SPEED)
        self._meeting = name, index, limit, 1
        return True

    def _part(self, seconds, pets):
        self._meeting = None
        self._meeting_at = seconds + self._minutes(self._rule.meeting_minutes)


def no_room(places, size):
    """Не хватает ли двоим места: places — свободные мониторы с рабочей областью."""
    return all(place.work.width < ROOM * size for place in places)

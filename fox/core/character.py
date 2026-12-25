"""Характер лисёнка: утро и ночь, редкие реплики и игра с курсором. Без Qt и Windows."""

import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from fox.core.categories import Category


@dataclass(frozen=True)
class CharacterRule:
    morning_from: float
    morning_to: float
    night_from: float
    night_to: float
    remark_after_minutes: float
    remark_pause_minutes: float
    same_topic_pause_minutes: float
    quiet_minutes: float
    after_game_minutes: float
    cursor_distance: float
    cursor_chance: float
    cursor_pause_minutes: float

    def __post_init__(self):
        if max(self.morning_from, self.morning_to, self.night_from, self.night_to) > 24:
            raise ValueError("в разделе character часы должны быть от 0 до 24")
        if self.cursor_chance > 1:
            raise ValueError("в разделе character cursor_chance должно быть от 0 до 1")


def in_hours(now, first, last):
    """Попадает ли время в промежуток. Он может переходить через полночь: с 23 до 5."""
    hour = now.hour + now.minute / 60
    if first <= last:
        return first <= hour < last
    return hour >= first or hour < last


def stretch_due(now, rule, last_day):
    """last_day — день, когда лисёнок потягивался в прошлый раз."""
    return last_day != now.date() and in_hours(now, rule.morning_from, rule.morning_to)


class Topic(Enum):
    STUDY = "study"
    GAMES = "games"
    NIGHT = "night"


REMARKS = {
    Topic.STUDY: (
        "Учимся? Я рядом!",
        "Как интересно! Я тоже почитаю.",
        "Шаг за шагом, и всё получится.",
        "Мне нравится учиться вместе с тобой.",
        "Если станет трудно, просто идём чуть медленнее.",
        "Кажется, мы оба становимся умнее.",
    ),
    Topic.GAMES: (
        "Как игра? Надеюсь, было весело!",
        "С возвращением! Я тут немного побегал.",
        "Играть здорово! Я вот за хвостом гонялся.",
        "Хорошая игра — хороший отдых.",
        "Ура, ты снова здесь!",
        "Расскажешь потом, что там было интересного?",
    ),
    Topic.NIGHT: (
        "Уже поздно… Я начинаю зевать.",
        "За окном совсем темно. Уютно тут с тобой.",
        "Ночью так тихо. Не забудь выспаться!",
        "Мои лапки уже хотят спать.",
        "Звёзды, наверное, уже вышли.",
        "Если устанешь, остальное подождёт до утра.",
    ),
}


class Remarks:
    """Решает, пора ли что-нибудь сказать. Реплики редкие и не повторяются подряд."""

    MAX_GAP = timedelta(seconds=60)  # отвлёкся ненадолго — занятие то же
    GAME_OVER = timedelta(seconds=30)  # игра не на экране дольше — значит, из неё вышли

    def __init__(self, rule, rng=None):
        self._rule = rule
        self._rng = rng or random.Random()
        self._since = {}  # Topic -> когда занятие началось
        self._seen = {}  # Topic -> когда его видели в последний раз
        self._said = {}  # Topic -> когда о нём говорили
        self._last = datetime.min
        self._quiet_until = datetime.min
        self._unused = {topic: [] for topic in Topic}
        self._previous = {}

    def observe(self, now, category):
        """category=None — человек сейчас ничем не занят."""
        if category is None:
            return
        self._see(Topic.STUDY, now, category is Category.STUDY)
        self._see(Topic.GAMES, now, category is Category.GAMES)
        self._see(Topic.NIGHT, now, in_hours(now, self._rule.night_from, self._rule.night_to))

    def quiet(self, now):
        """Только что было важное сообщение, поболтать можно позже."""
        self._quiet_until = now + timedelta(minutes=self._rule.quiet_minutes)

    def pick(self, now):
        """(тема, реплика) или None, если говорить рано."""
        if now < self._quiet_until or not self._passed(self._last, now, "remark_pause_minutes"):
            return None
        for topic in (Topic.GAMES, Topic.NIGHT, Topic.STUDY):
            said = self._said.get(topic, datetime.min)
            if self._fits(topic, now) and self._passed(said, now, "same_topic_pause_minutes"):
                self._last = self._said[topic] = now
                if topic is Topic.GAMES:
                    del self._seen[topic]  # об одной игре говорим один раз
                return topic, self._text(topic)
        return None

    def _see(self, topic, now, present):
        if not present:
            return
        if topic not in self._seen or now - self._seen[topic] > self.MAX_GAP:
            self._since[topic] = now
        self._seen[topic] = now

    def _fits(self, topic, now):
        if topic not in self._seen:
            return False
        seen = self._seen[topic]
        if not self._passed(self._since[topic], seen, "remark_after_minutes"):
            return False
        if topic is Topic.GAMES:  # во время самой игры не отвлекаем
            limit = timedelta(minutes=self._rule.after_game_minutes)
            return self.GAME_OVER <= now - seen <= limit
        return seen == now

    def _passed(self, start, now, pause):
        return now - start >= timedelta(minutes=getattr(self._rule, pause))

    def _text(self, topic):
        """Пока не прозвучат все реплики темы, ни одна не повторится."""
        unused = self._unused[topic]
        if not unused:
            unused.extend(text for text in REMARKS[topic] if text != self._previous.get(topic))
            self._rng.shuffle(unused)
        self._previous[topic] = unused.pop()
        return self._previous[topic]


class CursorPlay:
    """Решает, пора ли ловить курсор: он движется рядом, и лисёнок давно с ним не играл.

    Помнит только прошлое положение курсора, чтобы понять, что он движется.
    """

    GAP = 0.6  # ближе не подходит, чтобы не оказаться под курсором; в размерах лисёнка

    def __init__(self, rule, rng=None):
        self._rule = rule
        self._rng = rng or random.Random()
        self._cursor = None
        self._next = 0.0

    def wants(self, seconds, cursor, pet, size):
        """seconds — любые часы, идущие вперёд; pet — середина лап; size — рост лисёнка."""
        moved = self._cursor is not None and cursor != self._cursor
        self._cursor = cursor
        if not moved or seconds < self._next:
            return False
        dx, up = abs(cursor[0] - pet[0]) / size, (pet[1] - cursor[1]) / size
        near = self.GAP < dx <= self._rule.cursor_distance and -0.5 <= up <= 2
        return near and self._rng.random() < self._rule.cursor_chance

    def started(self, seconds):
        self._next = seconds + self._rule.cursor_pause_minutes * 60

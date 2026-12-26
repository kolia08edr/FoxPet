"""Характер лисёнка: утро и ночь, редкие реплики и игра с курсором. Без Qt и Windows."""

import random
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from fox.core.categories import Category, normalize_program

FREQUENCY_NAMES = {"rare": "Редко", "usual": "Обычно", "often": "Часто"}


@dataclass(frozen=True)
class CharacterRule:
    morning_from: float
    morning_to: float
    night_from: float
    night_to: float
    remark_after_minutes: float
    remark_pause_minutes: dict  # частота из настроек -> минуты
    same_topic_pause_minutes: dict
    quiet_minutes: float
    after_game_minutes: float
    long_game_minutes: float
    study_after_game_minutes: float
    long_work_minutes: float
    returned_minutes: float
    switch_count: float
    switch_minutes: float
    streak_from: float
    boss_low_share: float
    touch_chance: float
    touch_pause_minutes: float
    cursor_distance: float
    cursor_chance: float
    cursor_pause_minutes: float

    def __post_init__(self):
        if max(self.morning_from, self.morning_to, self.night_from, self.night_to) > 24:
            raise ValueError("в разделе character часы должны быть от 0 до 24")
        for name in ("cursor_chance", "touch_chance", "boss_low_share"):
            if getattr(self, name) > 1:
                raise ValueError(f"в разделе character {name} должно быть от 0 до 1")
        for name in ("remark_pause_minutes", "same_topic_pause_minutes"):
            value = getattr(self, name)
            if not isinstance(value, dict) or set(value) != set(FREQUENCY_NAMES):
                raise ValueError(f"в разделе character {name} должно содержать rare, usual и often")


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
    """О чём лисёнок говорит. Значение — имя раздела в config/phrases.toml."""

    CODE = "code"
    BROWSER = "browser"
    DRAWING = "drawing"
    VIDEO = "video"
    CHAT = "chat"
    DOCUMENTS = "documents"
    STUDY = "study"
    GAMES = "after_game"
    LONG_GAME = "after_long_game"
    STUDY_AFTER_GAME = "study_after_game"
    LONG_WORK = "long_work"
    SWITCHING = "switching"
    RETURNED = "returned"
    NIGHT = "night"
    STREAK_RISK = "streak_risk"
    BOSS_LOW = "boss_low"
    CAN_BUY = "can_buy"
    DAY_DONE = "day_done"
    HELD = "held"
    SHAKEN = "shaken"
    LANDED = "landed"
    PETTED = "petted"
    WOKEN = "woken"


# Темы, которые узнаются по программе: её имя ищется в поле programs этих разделов.
PROGRAM_TOPICS = (
    Topic.CODE, Topic.CHAT, Topic.DRAWING, Topic.DOCUMENTS, Topic.VIDEO, Topic.BROWSER,
)
DAILY_TOPICS = {Topic.STREAK_RISK, Topic.DAY_DONE, Topic.BOSS_LOW, Topic.CAN_BUY}


@dataclass(frozen=True)
class Facts:
    """Что сейчас с делами и прогрессом. Имена полей left, days, boss, item — это вставки в фразах."""

    worked_minutes: float = 0
    sad: bool = False
    day_done: bool = False  # сегодняшний день уже вошёл в серию
    days: str = ""  # серия, которая сегодня может прерваться: «5 дней»
    left: str = ""  # сколько сегодня осталось до серии: «20 мин»
    boss: str = ""  # босс, у которого мало здоровья
    item: str = ""  # вещь, на которую уже хватает монет


def topic_of(phrases, program, category):
    """О чём говорить при этой программе. None — молчать: игра или что-то незнакомое."""
    if category is None or category is Category.GAMES:
        return None
    name = normalize_program(program)
    topic = next((t for t in PROGRAM_TOPICS if name in phrases.programs[t]), None)
    if topic is Topic.BROWSER:
        # Лекция и ролик открыты в том же браузере, их различает категория.
        return {Category.STUDY: Topic.STUDY, Category.REST: Topic.VIDEO}.get(category, topic)
    if topic is None and category is Category.STUDY:
        return Topic.STUDY
    return topic


class Remarks:
    """Решает, пора ли что-нибудь сказать и в каком тоне. Помнит, что уже говорил."""

    MAX_GAP = timedelta(seconds=60)  # отвлёкся ненадолго — занятие то же
    GAME_OVER = timedelta(seconds=30)  # игра не на экране дольше — значит, из неё вышли
    GREETING = timedelta(minutes=5)  # здороваться позже уже странно
    TOUCH_QUIET = timedelta(minutes=1)
    MAX_USED = 500  # сколько сказанных фраз помнить

    def __init__(self, rule, phrases, rng=None, state=None):
        """state — то, что раньше вернул state(): память переживает перезапуск."""
        self._rule = rule
        self._phrases = phrases
        self._rng = rng or random.Random()
        self._since = {}  # Topic -> когда занятие началось
        self._seen = {}  # Topic -> когда его видели в последний раз
        self._topic = None  # тема программы, открытой сейчас
        self._program = None
        self._switches = deque()  # когда менялась программа
        self._present = None  # когда человек был за ПК в последний раз
        self._returned = None
        self._quiet_until = datetime.min
        self._touch_after = datetime.min
        self._restore(state or {})

    def set_phrases(self, phrases):
        """Питомца сменили: у нового свои фразы."""
        self._phrases = phrases

    def observe(self, now, category, program="", present=None):
        """category=None — время сейчас не считается. present — за ПК ли человек."""
        if present if present is not None else category is not None:
            away = now - self._present if self._present else timedelta()
            if away >= timedelta(minutes=self._rule.returned_minutes):
                self._returned = now
            self._present = now
        self._topic = topic_of(self._phrases, program, category)
        if category is None:
            return
        if program and program != self._program:
            if self._program is not None:
                self._switches.append(now)
            self._program = program
        recent = timedelta(minutes=self._rule.switch_minutes)
        while self._switches and now - self._switches[0] > recent:
            self._switches.popleft()
        if self._topic:
            self._see(self._topic, now, True)
        self._see(Topic.STUDY_AFTER_GAME, now, category is Category.STUDY)
        self._see(Topic.GAMES, now, category is Category.GAMES)
        self._see(Topic.NIGHT, now, self._is_night(now))

    def forget_presence(self):
        """Учёт стоял на паузе: где был человек, неизвестно."""
        self._present = self._returned = None
        self._switches.clear()

    def quiet(self, now):
        """Только что было важное сообщение, поболтать можно позже."""
        self._quiet_until = now + timedelta(minutes=self._rule.quiet_minutes)

    def ready(self, now, frequency="usual"):
        pause = self._pause("remark_pause_minutes", frequency)
        return now >= self._quiet_until and self._passed(self._last, now, pause)

    def pick(self, now, facts=Facts(), frequency="usual"):
        """(тема, реплика) или None, если говорить рано или не о чем."""
        if not self.ready(now, frequency):
            return None
        pause = self._pause("same_topic_pause_minutes", frequency)
        for topic in self._candidates(now, facts):
            said = self._said.get(topic, datetime.min)
            if topic in DAILY_TOPICS:
                free = said.date() != now.date()
            else:
                free = self._passed(said, now, pause)
            text = self._text(topic, facts, now) if free else None
            if text is None:
                continue
            self._last = self._said[topic] = now
            if topic in (Topic.GAMES, Topic.LONG_GAME, Topic.STUDY_AFTER_GAME):
                del self._seen[Topic.GAMES]  # об одной игре говорим один раз
            if topic is Topic.RETURNED:
                self._returned = None
            return topic, text
        return None

    def touch(self, now, topic, facts=Facts()):
        """Реплика на прикосновение или None: отвечает словами он редко."""
        if now < self._touch_after or now < self._quiet_until:
            return None
        if self._rng.random() >= self._rule.touch_chance:
            return None
        text = self._text(topic, facts, now)
        if text is not None:
            self._touch_after = now + timedelta(minutes=self._rule.touch_pause_minutes)
            self._quiet_until = max(self._quiet_until, now + self.TOUCH_QUIET)
        return text

    def state(self):
        return {
            "last": self._last.isoformat(),
            "said": {topic.value: when.isoformat() for topic, when in self._said.items()},
            "used": self._used,
        }

    def _restore(self, state):
        self._last = datetime.fromisoformat(state.get("last", datetime.min.isoformat()))
        known = {topic.value: topic for topic in Topic}
        self._said = {
            known[name]: datetime.fromisoformat(when)
            for name, when in state.get("said", {}).items() if name in known
        }
        self._used = list(state.get("used", []))  # сказанные фразы, последняя — в конце

    def _is_night(self, now):
        return in_hours(now, self._rule.night_from, self._rule.night_to)

    def _candidates(self, now, facts):
        """Темы, подходящие прямо сейчас, от важных к обычным."""
        found = []
        playing = self._seen.get(Topic.GAMES) == now
        here = self._present == now and not playing
        if here and self._returned and now - self._returned <= self.GREETING:
            found.append(Topic.RETURNED)
        if (game := self._finished_game(now)) and here:
            found.append(game)
        if here and facts.days and now.hour >= self._rule.streak_from:
            found.append(Topic.STREAK_RISK)
        if self._lasts(Topic.NIGHT, now):
            found.append(Topic.NIGHT)
        if not here:
            return found
        if facts.worked_minutes >= self._rule.long_work_minutes:
            found.append(Topic.LONG_WORK)
        if len(self._switches) >= self._rule.switch_count:
            found.append(Topic.SWITCHING)
        if facts.day_done:
            found.append(Topic.DAY_DONE)
        if facts.boss:
            found.append(Topic.BOSS_LOW)
        if facts.item:
            found.append(Topic.CAN_BUY)
        if self._topic and self._lasts(self._topic, now):
            found.append(self._topic)
        return found

    def _finished_game(self, now):
        """Какой темой отозваться на игру, из которой недавно вышли."""
        if Topic.GAMES not in self._seen:
            return None
        start, end = self._since[Topic.GAMES], self._seen[Topic.GAMES]
        if not self._passed(start, end, self._rule.remark_after_minutes):
            return None  # во время самой игры и после случайного запуска молчим
        if self._seen.get(Topic.STUDY_AFTER_GAME) == now:
            began = self._since[Topic.STUDY_AFTER_GAME]
            soon = end <= began <= end + timedelta(minutes=self._rule.study_after_game_minutes)
            return Topic.STUDY_AFTER_GAME if soon and self._lasts(Topic.STUDY_AFTER_GAME, now) else None
        if not self.GAME_OVER <= now - end <= timedelta(minutes=self._rule.after_game_minutes):
            return None
        long = self._passed(start, end, self._rule.long_game_minutes)
        return Topic.LONG_GAME if long else Topic.GAMES

    def _see(self, topic, now, present):
        if not present:
            return
        if topic not in self._seen or now - self._seen[topic] > self.MAX_GAP:
            self._since[topic] = now
        self._seen[topic] = now

    def _lasts(self, topic, now):
        """Занятие идёт сейчас и уже достаточно долго."""
        return self._seen.get(topic) == now and self._passed(
            self._since[topic], now, self._rule.remark_after_minutes
        )

    def _pause(self, name, frequency):
        pauses = getattr(self._rule, name)
        return pauses.get(frequency, pauses["usual"])

    @staticmethod
    def _passed(start, now, minutes):
        # Если часы перевели назад, прошлая отметка оказывается в будущем и уже ничего не значит.
        return now < start or now - start >= timedelta(minutes=minutes)

    def _gentle(self, now, facts):
        """Когда шутить не время: устал, поздно или лисёнок грустит."""
        return (
            facts.sad or facts.worked_minutes >= self._rule.long_work_minutes or self._is_night(now)
        )

    def _text(self, topic, facts, now):
        """Сначала то, что ещё не звучало, потом то, что звучало давно. None — фраз нет."""
        choices = self._phrases.choices(topic, self._gentle(now, facts))
        if not choices:
            return None
        fresh = [text for text in choices if text not in self._used]
        if not fresh:
            by_age = sorted(choices, key=self._used.index)
            fresh = by_age[:max(len(by_age) // 2, 1)]
        text = self._rng.choice(fresh)
        if text in self._used:
            self._used.remove(text)
        self._used.append(text)
        del self._used[:-self.MAX_USED]
        return text.format(boss=facts.boss, item=facts.item, days=facts.days, left=facts.left)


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

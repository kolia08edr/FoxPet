"""Подсчёт активного времени по регулярным наблюдениям. Без Qt, Windows и базы."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from fox.core.categories import Category, IdleLimits, classify, normalize_program


@dataclass(frozen=True)
class Sample:
    program: str
    title: str
    idle_seconds: float


@dataclass
class Segment:
    """Непрерывный кусок времени в одной программе. Заголовок окна сюда не попадает."""

    program: str
    category: Category
    start: datetime
    end: datetime
    seconds: float
    id: int | None = None


class Status(Enum):
    COUNTING = "counting"
    IDLE = "idle"  # слишком долго нет ввода
    SKIPPED = "skipped"  # исключение, блокировка экрана или нет активного окна
    PAUSED = "paused"


@dataclass(frozen=True)
class Observation:
    status: Status
    program: str = ""
    category: Category | None = None


def is_excluded(exclusions, program):
    program = normalize_program(program)
    return any(normalize_program(item) == program for item in exclusions)


class ActivityTracker:
    """save(segment) записывает кусок и проставляет ему id; повторный вызов обновляет запись."""

    MAX_GAP = 15.0  # дольше между наблюдениями — ПК спал, это время не считаем
    SAVE_EVERY = 30.0

    def __init__(self, save, rules=(), limits=None):
        self.rules = tuple(rules)
        self.limits = limits or IdleLimits()
        self.paused = False
        self._save = save
        self._segment = None
        self._last_time = None
        self._unsaved = 0.0

    def observe(self, now, sample):
        """sample=None — считать нечего."""
        elapsed = (now - self._last_time).total_seconds() if self._last_time else 0.0
        self._last_time = now
        if not 0 <= elapsed <= self.MAX_GAP:
            self._close()
            elapsed = 0.0
        if self.paused:
            return Observation(Status.PAUSED)
        if sample is None:
            self._close()
            return Observation(Status.SKIPPED)
        rule = classify(self.rules, sample.program, sample.title)
        if sample.idle_seconds > self.limits.seconds(rule.idle_mode):
            self._close()
            return Observation(Status.IDLE, sample.program, rule.category)
        self._count(now, elapsed, sample.program, rule.category)
        return Observation(Status.COUNTING, sample.program, rule.category)

    def set_paused(self, paused):
        if paused:
            self._close()
        self.paused = paused
        self._last_time = None

    def flush(self):
        """Дописывает в базу то, что ещё не сохранено."""
        if self._segment and self._unsaved > 0:
            self._unsaved = 0.0  # раньше записи: она может снова вызвать flush
            self._save(self._segment)

    def forget(self):
        """Забывает текущий кусок, не сохраняя: история удалена."""
        self._segment = None
        self._unsaved = 0.0
        self._last_time = None

    def _close(self):
        self.flush()
        self._segment = None

    def _count(self, now, elapsed, program, category):
        segment = self._segment
        same = (
            segment is not None and segment.program == program
            and segment.category is category and segment.start.date() == now.date()
        )
        if not same:
            self._close()
            segment = self._segment = Segment(program, category, now, now, 0.0)
        segment.end = now
        segment.seconds += elapsed
        self._unsaved += elapsed
        if self._unsaved >= self.SAVE_EVERY:
            self.flush()


class StudyMood:
    """Решает, пора ли питомцу учиться. Короткие переключения окон не считаются."""

    def __init__(self, delay=15.0):
        self.delay = delay
        self.studying = False
        self._since = None

    def update(self, now, observation):
        """True, если настроение изменилось."""
        wants = observation.status is Status.COUNTING and observation.category is Category.STUDY
        if wants == self.studying:
            self._since = None
            return False
        if self._since is None:
            self._since = now
        if (now - self._since).total_seconds() < self.delay:
            return False
        self.studying = wants
        self._since = None
        return True

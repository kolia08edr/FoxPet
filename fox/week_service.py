"""Собирает итоги недели и раз в неделю предлагает их посмотреть."""

import time
from datetime import date, timedelta

from PySide6.QtCore import QObject, Signal

from fox.core.categories import Category
from fox.core.tracker import Status
from fox.core.week import Week, best_streak, monday_of
from fox.reminder_service import PRESENT_SECONDS

BUSY = {Category.STUDY, Category.CREATIVE, Category.GAMES}
FREE_FOR = 60  # столько секунд человек не должен быть занят, чтобы его отвлечь


class WeekService(QObject):
    offered = Signal(object)  # понедельник недели, которая закончилась

    def __init__(self, activity, focus, database, balance, can_offer, today=date.today,
                 clock=time.monotonic, parent=None):
        """can_offer() — может ли питомец сейчас заговорить."""
        super().__init__(parent)
        self._activity = activity
        self._focus = focus
        self._db = database
        self._balance = balance
        self._can_offer = can_offer
        self._today = today
        self._clock = clock
        self._free_since = None
        activity.observed.connect(self.check)

    @property
    def last_week(self):
        """Понедельник последней закончившейся недели."""
        return monday_of(self._today()) - timedelta(days=7)

    @property
    def this_week(self):
        return monday_of(self._today())

    @property
    def first_week(self):
        """Понедельник первой недели, о которой что-то известно."""
        first = self._db.first_day()
        return min(monday_of(first), self.last_week) if first else self.last_week

    def week(self, monday):
        self._activity.tracker.flush()
        last, today = monday + timedelta(days=6), self._today()
        useful = {
            day: self._balance.useful_seconds(totals)
            for day, totals in self._db.daily_totals(date.min, last).items()
        }
        before = monday - timedelta(days=7)
        known = min(useful, default=today) <= before + timedelta(days=6)
        since = self._db.growth_since()
        recorded = since <= last
        coins = self._db.income_between(monday, last)
        return Week(
            monday=monday,
            useful=tuple(useful.get(monday + timedelta(days=i), 0.0) for i in range(7)),
            today=today,
            before=sum(useful.get(before + timedelta(days=i), 0) for i in range(7)) if known else None,
            skills=self._db.growth(monday, last) if recorded else None,
            coins=None if coins is None else round(coins),
            streak=best_streak(useful, self._balance.streak_minutes * 60, monday),
            quests=self._db.quests_between(monday),
            trips=self._db.trips_between(monday, last) if recorded else None,
            since=since if monday < since <= last else None,
        )

    def check(self, observation):
        """Предлагает при первом удобном случае после конца недели и только один раз."""
        monday = self.last_week
        if self._db.offered_week() == monday:
            return
        now, status = self._clock(), observation.status
        busy = status is Status.PAUSED or self._focus.active or (
            status is Status.COUNTING and observation.category in BUSY
        )
        if busy:
            self._free_since = None
            return
        if self._free_since is None:
            self._free_since = now
        if now - self._free_since < FREE_FOR or self._activity.idle > PRESENT_SECONDS:
            return
        if not self._db.daily_totals(monday, monday + timedelta(days=6)):
            self._db.save_offered_week(monday)  # человека не было, рассказывать не о чем
        elif self._can_offer():
            self._db.save_offered_week(monday)
            self.offered.emit(monday)

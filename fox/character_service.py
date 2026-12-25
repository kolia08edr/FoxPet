"""Следит, когда лисёнку потянуться и что сказать."""

from datetime import datetime

from PySide6.QtCore import QObject, Signal

from fox.core.character import Remarks, stretch_due
from fox.core.tracker import Status
from fox.reminder_service import PRESENT_SECONDS


class CharacterService(QObject):
    remarked = Signal(object, str)  # Topic и реплика

    def __init__(self, activity, focus, reminders, database, rule, can_act, stretch,
                 now=datetime.now, rng=None, parent=None):
        """can_act() — виден ли лисёнок и свободен ли; stretch() — False, если сейчас не может."""
        super().__init__(parent)
        self._activity = activity
        self._focus = focus
        self._reminders = reminders
        self._db = database
        self._rule = rule
        self._can_act = can_act
        self._stretch = stretch
        self._now = now
        self._remarks = Remarks(rule, rng)
        self._stretch_day = database.stretch_day()
        activity.observed.connect(self.check)

    def quiet(self):
        self._remarks.quiet(self._now())

    def check(self, observation):
        if observation.status is Status.PAUSED:
            return
        now = self._now()
        counting = observation.status is Status.COUNTING
        self._remarks.observe(now, observation.category if counting else None)
        if self._activity.idle > PRESENT_SECONDS or self._focus.active or not self._can_act():
            return
        if stretch_due(now, self._rule, self._stretch_day):
            if self._stretch():
                self._stretch_day = now.date()
                self._db.save_stretch_day(self._stretch_day)
            return
        if self._reminders.preferences.remarks and (picked := self._remarks.pick(now)):
            self.remarked.emit(*picked)

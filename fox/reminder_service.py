"""Напоминания о перерывах и вечерний итог."""

from datetime import datetime

from PySide6.QtCore import QObject, Signal

from fox.core.reminders import BreakReminder, break_text, focus_text, summary_due, summary_text
from fox.core.tracker import Status

PRESENT_SECONDS = 60  # если ввода не было дольше, человека может не быть у экрана


class ReminderService(QObject):
    reminded = Signal(str)

    def __init__(self, activity, quests, database, can_show, now=datetime.now, focus=None,
                 parent=None):
        """can_show() — False, пока из-за полного экрана лисёнку негде показаться."""
        super().__init__(parent)
        self._activity = activity
        self._quests = quests
        self._db = database
        self._can_show = can_show
        self._now = now
        self._break = BreakReminder()
        self.preferences = database.preferences()
        self._focus = focus
        self._call = None  # зов на перерыв после сессии: текст и минуты работы в тот момент
        if focus:
            focus.completed.connect(self._focus_completed)
        activity.observed.connect(self.check)

    def set_preferences(self, preferences):
        self.preferences = preferences
        self._db.save_preferences(preferences)

    def _focus_completed(self, coins):
        self._call = focus_text(coins), self._activity.worked_minutes
        self._call_for_break()

    def _call_for_break(self):
        """Зовёт сразу или после выхода из полного экрана, если перерыва ещё не было."""
        if self._call is None or not self._can_show():
            return
        text, worked_then = self._call
        self._call = None
        worked = self._activity.worked_minutes
        if worked >= worked_then:
            self._break.shown(worked)
            self.reminded.emit(text)

    def check(self, observation):
        if observation.status is Status.PAUSED:
            return
        self._call_for_break()
        if self._activity.idle > PRESENT_SECONDS:
            return
        if not self._can_show():
            return
        worked = self._activity.worked_minutes
        in_focus = self._focus is not None and self._focus.active  # сессия позовёт сама
        if not in_focus and self._break.due(worked, self.preferences):
            self.reminded.emit(break_text(worked))
        now = self._now()
        if summary_due(now, self.preferences, self._db.summary_day()):
            self._db.save_summary_day(now.date())
            self._activity.tracker.flush()
            self.reminded.emit(summary_text(*self._quests.day_facts()))

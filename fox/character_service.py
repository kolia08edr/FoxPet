"""Следит, когда лисёнку потянуться и что сказать."""

from datetime import datetime, timedelta

from PySide6.QtCore import QObject, Signal

from fox.core.character import Facts, Remarks, stretch_due
from fox.core.text import format_days, format_duration
from fox.core.tracker import Status
from fox.reminder_service import PRESENT_SECONDS

FACTS_FOR = timedelta(minutes=1)  # чаще в базу за прогрессом не ходим
MAX_TITLE = 30


def short(title):
    title = " ".join(title.split())
    return title if len(title) <= MAX_TITLE else title[:MAX_TITLE - 1].rstrip() + "…"


def collect_facts(activity, quests, game, rule):
    """Прогресс, о котором лисёнок может заговорить."""
    _, useful, _, streak = quests.day_facts()
    left = quests.streak_minutes * 60 - useful
    low = [b for b in game.bosses() if not b.defeated and 0 < b.left <= b.health * rule.boss_low_share]
    owned, coins = game.owned(), game.coins()
    items = [i for i in game.items if i.for_sale and i.id not in owned and i.price <= coins]
    return Facts(
        worked_minutes=activity.worked_minutes,
        sad=quests.sad,
        day_done=left <= 0,
        days=format_days(streak) if left > 0 and streak >= 2 else "",
        left=format_duration(max(left, 60)),
        boss=short(min(low, key=lambda b: b.left / b.health).title) if low else "",
        item=max(items, key=lambda i: i.price).title if items else "",
    )


class CharacterService(QObject):
    remarked = Signal(object, str)  # Topic и реплика

    def __init__(self, activity, focus, reminders, database, rule, phrases, can_act, stretch,
                 facts=Facts, now=datetime.now, rng=None, parent=None):
        """can_act() — виден ли лисёнок и свободен ли; stretch() — False, если сейчас не может.

        facts() — Facts, спрашивается, только когда пора говорить.
        """
        super().__init__(parent)
        self._activity = activity
        self._focus = focus
        self._reminders = reminders
        self._db = database
        self._rule = rule
        self._can_act = can_act
        self._stretch = stretch
        self._collect = facts
        self._facts = None  # (когда собраны, Facts)
        self._now = now
        self._paused = False
        self._remarks = Remarks(rule, phrases, rng, database.remarks_state())
        self._stretch_day = database.stretch_day()
        activity.observed.connect(self.check)

    def set_phrases(self, phrases):
        self._remarks.set_phrases(phrases)

    def quiet(self):
        self._remarks.quiet(self._now())

    def check(self, observation):
        self._paused = observation.status is Status.PAUSED
        if self._paused:
            self._remarks.forget_presence()
            return
        now = self._now()
        counting = observation.status is Status.COUNTING
        here = self._activity.idle <= PRESENT_SECONDS
        self._remarks.observe(
            now, observation.category if counting else None, observation.program, counting or here
        )
        if not here or self._focus.active or not self._can_act():
            return
        if stretch_due(now, self._rule, self._stretch_day):
            if self._stretch():
                self._stretch_day = now.date()
                self._db.save_stretch_day(self._stretch_day)
            return
        preferences = self._reminders.preferences
        if not preferences.remarks or not self._remarks.ready(now, preferences.remark_frequency):
            return
        if picked := self._remarks.pick(now, self._fresh_facts(now), preferences.remark_frequency):
            self._db.save_remarks_state(self._remarks.state())
            self.remarked.emit(*picked)

    def touched(self, topic):
        """Лисёнка взяли, погладили или разбудили. Изредка он отвечает словами."""
        if self._paused or not self._reminders.preferences.remarks or self._focus.active:
            return
        now = self._now()
        if self._can_act() and (text := self._remarks.touch(now, topic, self._fresh_facts(now))):
            self._db.save_remarks_state(self._remarks.state())
            self.remarked.emit(topic, text)

    def _fresh_facts(self, now):
        if self._facts is None or not timedelta() <= now - self._facts[0] < FACTS_FOR:
            self._facts = now, self._collect()
        return self._facts[1]

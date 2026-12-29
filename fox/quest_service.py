"""Следит за квестами, серией дней и грустью лисёнка."""

from dataclasses import dataclass
from datetime import date

from PySide6.QtCore import QObject, Signal

from fox.core.quests import Quest, Repeat, period_key, period_range


@dataclass(frozen=True)
class QuestState:
    quest: Quest
    progress: float
    done: bool


class QuestService(QObject):
    completed = Signal(object)  # Quest
    sad_changed = Signal(bool)

    def __init__(self, activity, database, balance, today=date.today, parent=None):
        super().__init__(parent)
        self._activity = activity
        self._db = database
        self._balance = balance
        self._today = today
        self.streak = database.streak(today())
        self.sad = False
        activity.progressed.connect(self.evaluate)
        activity.observed.connect(self.refresh_mood)

    @property
    def streak_minutes(self):
        return self._balance.streak_minutes

    def quests(self):
        custom = [
            Quest(f"custom:{number}", title, repeat, skill, self._balance.custom_experience[repeat])
            for number, title, repeat, skill in self._db.custom_quests()
        ]
        return list(self._balance.quests) + custom

    def states(self, day=None):
        day = day or self._today()
        facts = {}
        for repeat in Repeat:
            first, last = period_range(repeat, day)
            totals = {}
            for by_category in self._db.daily_totals(first, last).values():
                for category, seconds in by_category.items():
                    totals[category] = totals.get(category, 0) + seconds
            done = self._db.quests_done(period_key(repeat, day))
            facts[repeat] = totals, self._db.breaks(first, last), done
        result = []
        for quest in self.quests():
            totals, breaks, done = facts[quest.repeat]
            progress = 0 if quest.manual else quest.progress(totals, breaks)
            result.append(QuestState(quest, progress, quest.id in done))
        return result

    def evaluate(self, day):
        """Проверяет цели за день, в который добавилось время."""
        useful = self._balance.useful_seconds(self._db.totals(day))
        if useful >= self._balance.streak_minutes * 60:
            streak = self.streak.mark(day)
            if streak != self.streak:
                self.streak = streak
                self._db.save_streak(streak)
                self.refresh_mood()
        for state in self.states(day):
            quest = state.quest
            if not quest.manual and not state.done and state.progress >= quest.target:
                self._complete(quest, day)

    def complete_manual(self, quest):
        self._complete(quest, self._today())

    def _complete(self, quest, day):
        today = self._today()
        coins = self._balance.coins.quest(quest.repeat) * self.factor()
        period = period_key(quest.repeat, day)
        if self._db.complete_quest(quest, period, coins, self._balance, today):
            self._activity.reload_hero()
            self.completed.emit(quest)

    def add_custom(self, title, repeat, skill):
        self._db.add_custom_quest(title, repeat, skill)

    def remove_custom(self, quest):
        self._db.remove_custom_quest(int(quest.id.removeprefix("custom:")))

    @property
    def custom_limits(self):
        """(сколько своих квестов в день приносят награду, сколько монет они дают самое большее)"""
        return self._balance.custom_rewarded, self._balance.custom_coins

    @property
    def has_bonus(self):
        return bool(self._balance.bonus.per_day)

    def factor(self):
        """Во сколько раз серия увеличивает монеты сегодня."""
        return self._balance.bonus.factor(self.current_streak())

    def current_streak(self):
        return self.streak.current(self._today())

    def refresh_mood(self, *_):
        sad = self.streak.days_idle(self._today()) >= self._balance.sad_after_days
        if sad != self.sad:
            self.sad = sad
            self.sad_changed.emit(sad)

    def day_facts(self):
        """(всего секунд, полезных секунд, выполнено квестов сегодня, серия)"""
        today = self._today()
        totals = self._db.totals(today)
        done = sum(state.done for state in self.states() if state.quest.repeat is Repeat.DAY)
        return (
            sum(totals.values()), self._balance.useful_seconds(totals), done, self.current_streak()
        )

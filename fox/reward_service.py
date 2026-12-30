"""Выдаёт достижения и праздничные подарки и сообщает о них, когда это не мешает."""

from datetime import date

from PySide6.QtCore import QObject, Signal

from fox.core.achievements import AchievementKind, newly_earned, news_text
from fox.core.tracker import Status
from fox.reminder_service import PRESENT_SECONDS


class RewardService(QObject):
    changed = Signal()  # появились новые достижения
    announced = Signal(str)

    def __init__(self, activity, quests, game, focus, database, balance, can_show,
                 today=date.today, parent=None):
        """can_show() — False, пока из-за полного экрана лисёнку негде показаться."""
        super().__init__(parent)
        self._activity = activity
        self._quests = quests
        self._game = game
        self._focus = focus
        self._db = database
        self._balance = balance
        self._can_show = can_show
        self._today = today
        self._checked_day = None
        self._earned = database.earned()
        self._news = database.news()  # осталось с прошлого запуска
        self.check()
        activity.progressed.connect(self.check)
        focus.completed.connect(self.check)
        activity.observed.connect(self._observed)

    @property
    def focus_minutes(self):
        return self._balance.focus.counts_from_minutes

    def facts(self):
        """Лучшее за всё время: по нему выдаются достижения."""
        return {
            AchievementKind.STREAK: self._quests.streak.best,
            AchievementKind.BOSSES: self._db.victories(self._balance.items),
            AchievementKind.FOCUS: self._db.focus_sessions(),
            AchievementKind.BREAKS: self._db.breaks_total(),
        }

    def states(self):
        """[(достижение, получено ли, сколько сделано сейчас)]"""
        progress = {**self.facts(), AchievementKind.STREAK: self._quests.current_streak()}
        return [
            (item, item.id in self._earned, progress[item.kind])
            for item in self._balance.achievements
        ]

    def check(self, *_):
        today = self._today()
        new = newly_earned(self._balance.achievements, self.facts(), self._earned)
        if new:
            self._db.add_achievements(new, today)
            self._earned |= {item.id for item in new}
        gifts = self._give_gifts(today)
        if new or gifts:
            self._news = self._db.news()
            self._game.refresh()
            self.changed.emit()

    def _give_gifts(self, today):
        """Подарок достаётся один раз и остаётся навсегда. True, если что-то подарено."""
        if today == self._checked_day:
            return False
        self._checked_day = today
        if today not in self._balance.holidays:
            return False
        owned = self._game.owned()
        gifts = [item for item in self._balance.items if item.gift and item.id not in owned]
        for item in gifts:
            self._db.give(item)
        return bool(gifts)

    def _observed(self, observation):
        if self._today() != self._checked_day:
            self.check()  # праздники могли начаться, пока программа работает
            self._game.refresh()  # или закончиться: тогда снег убираем
        if not self._news or observation.status is Status.PAUSED:
            return
        if self._activity.idle > PRESENT_SECONDS or self._focus.active or not self._can_show():
            return
        news, self._news = self._news, []
        self._db.save_news([])
        for entry in news:
            if text := news_text(entry, self._balance.achievements, self._balance.items):
                self.announced.emit(text)

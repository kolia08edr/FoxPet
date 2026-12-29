"""Сундук дня, задание дня и находки: следит за временем и выдаёт монеты ровно один раз."""

import random
from datetime import date

from PySide6.QtCore import QObject, Signal

from fox.core.categories import Category
from fox.core.income import Finds
from fox.core.quests import Repeat
from fox.core.tasks import RECENT_DAYS, choose


class DailyService(QObject):
    changed = Signal()
    chest_found = Signal()
    task_done = Signal(object, int)  # Task, сколько монет

    def __init__(self, activity, quests, game, focus, database, balance, tasks,
                 today=date.today, rng=None, parent=None):
        super().__init__(parent)
        self._quests = quests
        self._game = game
        self._db = database
        self._balance = balance
        self._tasks = tasks
        self._today = today
        self._rng = rng or random.Random()
        self._day = None  # день, для которого задание уже выбрано
        self._useful = (None, 0.0)  # день и полезные секунды в прошлый раз
        self.finds = Finds(balance.finds, self._rng)
        self._check(today(), quiet=True)
        activity.progressed.connect(self._check)
        activity.observed.connect(self._new_day)
        quests.completed.connect(lambda _: self._check(self._today()))
        focus.completed.connect(lambda _: self._check(self._today()))

    def _new_day(self, *_):
        if self._today() != self._day:
            self._check(self._today())

    def _check(self, day, quiet=False):
        """day — день, за который добавилось время: после полуночи это ещё может быть вчера."""
        self._count_useful(day)
        found = self._find_chest(day)
        self._choose_task(self._today())
        finished = [self._finish_task(d) for d in dict.fromkeys((day, self._today()))]
        if found or any(finished):
            self._game.refresh()
        self.changed.emit()
        if quiet:
            return
        if found:
            self.chest_found.emit()
        for done in filter(None, finished):
            self.task_done.emit(*done)

    def _useful_seconds(self, day):
        return self._balance.useful_seconds(self._db.totals(day))

    # --- сундук -----------------------------------------------------------

    @property
    def chests(self):
        """Сколько сундуков ещё не открыто."""
        return len(self._db.chests())

    @property
    def chest_minutes(self):
        return self._balance.chest.minutes

    def chest_state(self):
        """(сделано секунд, нужно секунд, выдан ли уже сегодняшний)"""
        today, needed = self._today(), self._balance.chest.minutes * 60
        return min(self._useful_seconds(today), needed), needed, self._db.has_chest(today)

    def _find_chest(self, day):
        rule = self._balance.chest
        if not rule.minutes or self._db.has_chest(day):
            return False
        if self._useful_seconds(day) < rule.minutes * 60:
            return False
        factor = self._db.factor(self._balance.bonus, self._today())
        return self._db.add_chest(day, rule.roll(factor, self._rng))

    def open_chests(self):
        """Открывает все сразу. Сколько в них было монет, 0 — нечего открывать."""
        coins = self._db.open_chests(self._today())
        if coins:
            self._game.refresh()
            self._check(self._today())
        return coins

    # --- задание ----------------------------------------------------------

    @property
    def task_coins(self):
        return round(self._balance.task.coins)

    def task(self):
        """(Task, Facts, выполнено ли, можно ли заменить) или None."""
        self._choose_task(self._today())
        row = self._db.task(self._today())
        task = self._by_id(row[0]) if row else None
        if task is None:
            return None
        _, skipped, done = row
        return task, self._facts(self._today()), done, not done and skipped is None

    def replace_task(self):
        """Меняет задание на другое, один раз в день."""
        today = self._today()
        row = self._db.task(today)
        if row is None:
            return False
        new = self._pick(today)
        replaced = new is not None and self._db.replace_task(today, new.id)
        self.changed.emit()
        return replaced

    def _by_id(self, name):
        return next((task for task in self._tasks if task.id == name), None)

    def _pick(self, day):
        off = {
            name for name, on in (
                ("chest", self._balance.chest.minutes), ("finds", self._balance.finds.coins_per_day),
            ) if not on
        }
        return choose(
            self._tasks, self._db.recent_tasks(day, RECENT_DAYS), self._facts(day), off, self._rng
        )

    def _choose_task(self, today):
        if not self._balance.task.coins:
            self._day = today
            return
        row = self._db.task(today)
        if row is None:
            if task := self._pick(today):
                self._db.add_task(today, task.id)
        elif self._by_id(row[0]) is None:  # из tasks.toml убрали: даём другое, замена остаётся
            if task := self._pick(today):
                self._db.swap_task(today, task.id)
        self._day = today

    def _finish_task(self, day):
        """(Task, монеты), если только что выполнено."""
        row = self._db.task(day)
        task = self._by_id(row[0]) if row and not row[2] else None
        if task is None or not self._balance.task.coins or not task.done(self._facts(day)):
            return None
        if not self._db.finish_task(day, self._balance.task.coins, self._today()):
            return None
        return task, self.task_coins

    def _facts(self, day):
        totals = self._db.totals(day)
        ready = {q.id for q in self._balance.quests if q.repeat is Repeat.DAY}
        numbers = self._db.income_numbers(day)
        return {
            "useful": self._balance.useful_seconds(totals),
            "study": totals.get(Category.STUDY, 0),
            "creative": totals.get(Category.CREATIVE, 0),
            "order": totals.get(Category.ORDER, 0),
            "breaks": self._db.breaks(day, day),
            "focus": numbers.get("focus", 0),
            "quests": len(ready & self._db.quests_done(day.isoformat())),
            "chest": numbers.get("chest", 0),
            "finds": numbers.get("find", 0),
        }

    # --- находки ----------------------------------------------------------

    def _count_useful(self, day):
        useful = self._useful_seconds(day)
        known, before = self._useful
        if known == day:
            self.finds.work(useful - before)
        self._useful = day, useful

    def find_due(self):
        """Пора ли выкопать монетку: время подошло, а дневной предел ещё не выбран."""
        return self.finds.due and self._db.find_left(self._today(), self._balance.finds) >= 1

    def pick_find(self, value):
        """Монетку подобрали. Сколько начислено."""
        coins = self._db.pay_find(self._today(), value, self._balance.finds)
        self._game.refresh()
        self._check(self._today())
        return coins

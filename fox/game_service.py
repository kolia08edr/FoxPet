"""Монеты, вещи, боссы и внешний вид лисёнка."""

from datetime import date

from PySide6.QtCore import QObject, Signal

from fox.core.items import ItemKind, Look


class GameService(QObject):
    changed = Signal()  # монеты, вещи или боссы
    look_changed = Signal(object)  # Look

    def __init__(self, activity, quests, database, balance, today=date.today, parent=None):
        super().__init__(parent)
        self._activity = activity
        self._db = database
        self._balance = balance
        self._today = today
        self.items = balance.items
        self.look = self._current_look()
        activity.progressed.connect(self.refresh)
        quests.completed.connect(self.refresh)

    def refresh(self, *_):
        look = self._current_look()
        if look != self.look:
            self.look = look
            self.look_changed.emit(look)
        self.changed.emit()

    def _current_look(self):
        hero = self._activity.hero
        form = self._balance.evolution.form(hero.level.number, hero.main_skill)
        owned = self._db.inventory()
        worn = {item.kind.value: item.id for item in self.items if owned.get(item.id)}
        snow = ItemKind.HOUSE.value in worn and self._today() in self._balance.holidays
        return Look(form, **{kind.value: worn.get(kind.value) for kind in ItemKind}, snow=snow)

    # --- вещи -------------------------------------------------------------

    def coins(self):
        return int(self._db.coins())

    def complete_focus(self, rule):
        self._db.complete_focus(rule.coins, rule.counts)
        self.changed.emit()

    def owned(self):
        """{id вещи: надета ли}"""
        return self._db.inventory()

    def buy(self, item):
        if item.for_sale and self._db.buy(item):
            self.refresh()

    def toggle(self, item):
        """Надевает вещь вместо другой того же вида или снимает её."""
        self._db.equip(item, not self._db.inventory()[item.id])
        self.refresh()

    # --- боссы ------------------------------------------------------------

    def bosses(self):
        return self._db.bosses()

    def boss_categories(self):
        return list(self._balance.gains)

    def add_boss(self, title, category, hours):
        self._db.add_boss(title, category, hours * self._balance.damage_per_hour)
        self.changed.emit()

    def remove_boss(self, boss):
        self._db.remove_boss(boss.id)
        self.changed.emit()

    def hours(self, health):
        return health / self._balance.damage_per_hour

    def item_title(self, item_id):
        return next((item.title for item in self.items if item.id == item_id), None)

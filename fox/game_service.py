"""Монеты, вещи, боссы, вид питомца и его внешность."""

from dataclasses import replace
from datetime import date

from PySide6.QtCore import QObject, Signal

from fox.core.items import ItemKind, Look
from fox.core.species import find_species, load_species

MAIN, SECOND = "main", "second"


class GameService(QObject):
    changed = Signal()  # монеты, вещи или боссы
    look_changed = Signal(object)  # Look
    species_changed = Signal(object)  # Species
    pair_changed = Signal()  # второй питомец появился, сменился, скрыт или показан

    def __init__(self, activity, quests, database, balance, today=date.today, kinds=None, parent=None):
        super().__init__(parent)
        self._activity = activity
        self._db = database
        self._balance = balance
        self._quests = quests
        self._today = today
        self.items = balance.items
        self.kinds = kinds or load_species()
        self.main = find_species(self.kinds, database.species())  # с кем человек начал
        self._pair = database.companion()
        self._settle()
        self.change_price = balance.change_price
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
        return Look(form, **{kind.value: worn.get(kind.value) for kind in ItemKind}, snow=snow,
                    body=self.species.body)

    @property
    def friend_look(self):
        """Вещи и уровень у питомцев общие, разные только рисунки."""
        return replace(self.look, body=self.friend.body) if self.friend else None

    # --- вещи -------------------------------------------------------------

    def coins(self):
        return int(self._db.coins())

    def income(self):
        """{Source: монеты} за сегодня."""
        return self._db.income(self._today())

    def focus_coins(self, rule):
        """Бонус за фокус-сессию вместе с множителем серии."""
        return rule.coins * self._quests.factor()

    def complete_focus(self, rule):
        """Сколько монет начислено."""
        coins = self.focus_coins(rule)
        self._db.complete_focus(coins, rule.counts, self._today())
        self.changed.emit()
        return coins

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

    # --- питомец ----------------------------------------------------------
    #
    # species — старший: он ходит в походы, говорит и приносит сундук. Обычно это main, но если
    # его скрыли, старшим становится второй. friend — тот, кто на экране кроме старшего.

    @property
    def second(self):
        """Вид второго питомца или None, если его не заводили."""
        name = self._pair["species"]
        kind = next((kind for kind in self.kinds if kind.id == name), None)
        return kind if kind is not self.main else None

    @property
    def hidden(self):
        """Кого из двоих скрыли: MAIN, SECOND или None."""
        return self._pair["hidden"] if self.second else None

    @property
    def friend(self):
        if self.second is None:
            return None
        other = SECOND if self._pair["lead"] == MAIN else MAIN
        return None if self.hidden == other else self._who(other)

    def _who(self, role):
        return self.main if role == MAIN else self.second

    def _settle(self, back=False):
        """Решает, кто старший. True, если он сменился."""
        lead = self._pair["lead"]
        if self.second is None:
            lead = MAIN
        elif self.hidden == lead or not back:  # кто вернулся из похода, тот и входит
            lead = SECOND if self.hidden == MAIN else MAIN
        if self.second and self._db.away():  # вернётся тот же, кто ушёл
            lead = self._pair["lead"]
        if lead != self._pair["lead"]:
            self._pair["lead"] = lead
            self._db.save_companion(lead=lead)
        old, self.species = getattr(self, "species", None), self._who(lead)
        return self.species is not old

    def settle(self, back=False):
        """Старший вернулся из похода (back) или пара изменилась."""
        if self._settle(back):
            self.species_changed.emit(self.species)
        self.refresh()
        self.pair_changed.emit()

    def set_hidden(self, role):
        """Скрывает одного из двоих: MAIN, SECOND или None. Прогресс у них общий и остаётся."""
        if self.second is None or role == self.hidden:
            return
        self._db.save_companion(hidden=role)
        self._pair = self._db.companion()
        self.settle()

    def choose_second(self, species):
        """Заводит второго питомца бесплатно, а потом меняет его за change_price."""
        if not self._db.choose_companion(species.id, self.change_price):
            return False
        self._pair = self._db.companion()
        self.settle()
        return True

    def change_species(self, species):
        """Меняет главного. False, если монет не хватило или такой питомец уже есть."""
        if not self._db.change_species(species.id, self.change_price):
            return False
        self.main = species
        self.settle()
        return True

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
        return next((item.name for item in self.items if item.id == item_id), None)

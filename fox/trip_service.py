"""Отправляет питомца в поход, следит за временем и сообщает, что он вернулся."""

import random

from PySide6.QtCore import QObject, Signal

from fox.core.trips import RECENT, TripState, loot_text, plan_trip


class TripService(QObject):
    changed = Signal()  # начался, продвинулся или закончился
    departed = Signal()
    returned = Signal()  # дошёл до конца или его позвали домой

    def __init__(self, activity, game, database, rules, texts, rng=None, parent=None,
                 enabled=True):
        """rules — {Length: LengthRule}, texts — TripTexts, enabled — False, если выключены."""
        super().__init__(parent)
        self._activity = activity
        self._game = game
        self._db = database
        self._texts = texts
        self._rng = rng or random.Random()
        self.rules = rules
        self.enabled = enabled
        self.trip = database.trip()  # последний: идёт, закончен или None
        activity.progressed.connect(self._progress)
        activity.paused_changed.connect(lambda _: self.changed.emit())

    @property
    def away(self):
        return self.trip is not None and self.trip.state is TripState.AWAY

    @property
    def story_waits(self):
        """Вернулся, но ещё ничего не рассказал."""
        return self.trip is not None and self.trip.state is TripState.BACK

    @property
    def paused(self):
        return self._activity.paused

    def start(self, length):
        """False, если он уже в походе."""
        self._activity.tracker.flush()  # прошлое время в поход не идёт
        trip = plan_trip(
            length, self.rules[length], self._texts.of(self._game.species), self._texts.souvenirs,
            self._db.stories(RECENT), self._db.souvenirs(), self._rng,
        )
        if not self._db.start_trip(trip):
            return False
        self.trip = self._db.trip()
        self.departed.emit()
        self.changed.emit()
        return True

    def recall(self):
        """Зовёт домой без добычи. Если он как раз дошёл сам, добыча остаётся."""
        self._activity.tracker.flush()
        if self._db.cancel_trip():
            self.trip = self._db.trip()
            self.returned.emit()
            self.changed.emit()

    def told(self):
        self._db.save_told(self.trip)
        self.trip = self._db.trip()
        self.changed.emit()

    def loot(self):
        """Что он принёс в последний раз."""
        return loot_text(self.trip, self._texts.souvenir(self.trip.souvenir))

    def souvenirs(self):
        """[(сувенир, сколько штук)]"""
        owned = self._db.souvenirs()
        return [(item, owned.get(item.id, 0)) for item in self._texts.souvenirs]

    def _progress(self, *_):
        if not self.away:
            return
        self.trip = self._db.trip()
        if not self.away:
            self._game.refresh()  # монеты
            self.returned.emit()
        self.changed.emit()

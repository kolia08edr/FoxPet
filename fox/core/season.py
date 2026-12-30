"""Праздничный период. Он может переходить через Новый год."""

from dataclasses import dataclass
from datetime import date

from fox.core.i18n import tr


@dataclass(frozen=True)
class Season:
    """Первый и последний день включительно, как (месяц, день)."""

    first: tuple
    last: tuple

    def __contains__(self, day):
        now = day.month, day.day
        if self.first <= self.last:
            return self.first <= now <= self.last
        return now >= self.first or now <= self.last


def parse_day(text):
    """«20.12» -> (12, 20)"""
    try:
        day, month = (int(part) for part in text.split("."))
        date(2024, month, day)  # високосный год, чтобы подошло и 29 февраля
    except (ValueError, AttributeError):
        raise ValueError(tr("error.date", text=repr(text))) from None
    return month, day

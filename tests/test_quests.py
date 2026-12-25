from datetime import date, datetime, timedelta

import pytest

from fox.core.quests import Repeat, Streak, period_key, period_range
from fox.core.reminders import BreakReminder, Preferences, summary_due, summary_text
from fox.core.text import format_days, format_duration

FRIDAY = date(2026, 12, 25)


def test_periods():
    assert period_key(Repeat.DAY, FRIDAY) == "2026-12-25"
    assert period_key(Repeat.WEEK, FRIDAY) == "2026-W52"
    assert period_range(Repeat.WEEK, FRIDAY) == (date(2026, 12, 21), date(2026, 12, 27))


def test_week_across_new_year_is_one_period():
    keys = {period_key(Repeat.WEEK, date(2026, 12, 28) + timedelta(days=i)) for i in range(7)}
    assert keys == {"2026-W53"}


def test_streak():
    day = timedelta(days=1)
    streak = Streak(since=FRIDAY)
    assert streak.current(FRIDAY) == 0
    streak = streak.mark(FRIDAY).mark(FRIDAY).mark(FRIDAY + day)
    assert (streak.count, streak.current(FRIDAY + day)) == (2, 2)
    assert streak.current(FRIDAY + 2 * day) == 2  # сегодня ещё можно успеть
    assert streak.current(FRIDAY + 3 * day) == 0
    streak = streak.mark(FRIDAY + 5 * day)
    assert (streak.count, streak.best) == (1, 2)


def test_late_segment_of_yesterday_does_not_break_streak():
    streak = Streak(since=FRIDAY).mark(FRIDAY)
    assert streak.mark(FRIDAY - timedelta(days=1)) is streak


def test_days_idle_counts_from_first_launch():
    streak = Streak(since=FRIDAY)
    assert streak.days_idle(FRIDAY + timedelta(days=2)) == 2
    assert streak.mark(FRIDAY + timedelta(days=2)).days_idle(FRIDAY + timedelta(days=3)) == 1


def test_break_reminder_repeats_until_break():
    reminder, preferences = BreakReminder(), Preferences(break_minutes=50)
    due = [minute for minute in range(100) if reminder.due(minute, preferences)]
    assert due == [50, 70, 90]
    assert not reminder.due(0, preferences)  # после перерыва счёт начинается заново
    assert reminder.due(50, preferences)


def test_break_reminder_can_be_disabled():
    assert not BreakReminder().due(500, Preferences(break_reminder=False))


@pytest.mark.parametrize("hour, shown, enabled, due", [
    (20, None, True, False), (21, None, True, True), (23, FRIDAY - timedelta(days=1), True, True),
    (22, FRIDAY, True, False), (22, None, False, False),
])
def test_summary_time(hour, shown, enabled, due):
    now = datetime(2026, 12, 25, hour)
    assert summary_due(now, Preferences(day_summary=enabled), shown) is due


def test_texts():
    assert [format_days(n) for n in (0, 1, 3, 5, 11, 21, 112)] == [
        "0 дней", "1 день", "3 дня", "5 дней", "11 дней", "21 день", "112 дней",
    ]
    assert [format_duration(s) for s in (59, 60, 3725)] == ["0 мин", "1 мин", "1 ч 2 мин"]
    assert summary_text(7200, 3600, 2, 0) == (
        "Итог дня\nЗа ПК: 2 ч 0 мин, из них с пользой: 1 ч 0 мин\nВыполнено: 2 квеста"
    )

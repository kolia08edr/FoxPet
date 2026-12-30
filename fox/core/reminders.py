"""Когда напомнить о перерыве и показать итог дня."""

from dataclasses import dataclass

from fox.core.i18n import tr
from fox.core.text import format_coins, format_days, format_duration


@dataclass(frozen=True)
class Preferences:
    break_reminder: bool = True
    break_minutes: int = 50
    day_summary: bool = True
    summary_time: str = "21:00"
    sounds: bool = True
    remarks: bool = True
    remark_frequency: str = "usual"  # из FREQUENCIES


class BreakReminder:
    """Напоминает после долгой работы и повторяет, если перерыва так и не было."""

    REPEAT_MINUTES = 20

    def __init__(self):
        self._shown_at = None  # сколько минут работы было, когда звали отдохнуть

    def shown(self, worked_minutes):
        """Отдохнуть уже позвали, следующее напоминание не раньше чем через REPEAT_MINUTES."""
        self._shown_at = worked_minutes

    def due(self, worked_minutes, preferences):
        if self._shown_at is not None and worked_minutes < self._shown_at:
            self._shown_at = None  # был перерыв
        if not preferences.break_reminder or worked_minutes < preferences.break_minutes:
            return False
        if self._shown_at is not None and worked_minutes < self._shown_at + self.REPEAT_MINUTES:
            return False
        self.shown(worked_minutes)
        return True


def summary_due(now, preferences, last_shown):
    """last_shown — день, за который итог уже показан."""
    return (
        preferences.day_summary and last_shown != now.date()
        and f"{now:%H:%M}" >= preferences.summary_time
    )


def break_text(worked_minutes):
    return tr("message.break", time=format_duration(worked_minutes * 60))


def focus_text(coins):
    first = tr("focus.finished")
    if round(coins):
        first += " " + tr("focus.bonus", coins=format_coins(round(coins)))
    return f"{first}\n{tr('focus.rest')}"


def summary_text(total_seconds, useful_seconds, quests_done, streak_days):
    lines = [
        tr("message.summary"),
        tr("message.summary_time", total=format_duration(total_seconds),
           useful=format_duration(useful_seconds)),
        tr("message.summary_quests", quests=tr("format.quests", n=quests_done)),
    ]
    if streak_days:
        lines.append(tr("quests.streak", days=format_days(streak_days)))
    return "\n".join(lines)

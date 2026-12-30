"""Подписи для времени и чисел на языке программы."""

import math

from fox.core.i18n import tr


def format_duration(seconds):
    minutes = int(seconds // 60)
    if minutes < 60:
        return tr("format.minutes", n=minutes)
    return tr("format.hours", hours=minutes // 60, n=minutes % 60)


def format_brief(seconds):
    """То же, но целые часы без минут: «1 ч»."""
    if seconds >= 3600 and not int(seconds // 60) % 60:
        return tr("format.round_hours", n=int(seconds // 3600))
    return format_duration(seconds)


def format_clock(seconds):
    """Остаток таймера: 25:00, 0:07. Неполная секунда считается целой."""
    seconds = math.ceil(seconds)
    return f"{seconds // 60}:{seconds % 60:02}"


def format_days(number):
    return tr("format.days", n=number)


def format_coins(number):
    return tr("format.coins", n=number)

"""Русские подписи для времени и чисел."""

import math


def format_duration(seconds):
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} мин"
    return f"{minutes // 60} ч {minutes % 60} мин"


def format_clock(seconds):
    """Остаток таймера: 25:00, 0:07. Неполная секунда считается целой."""
    seconds = math.ceil(seconds)
    return f"{seconds // 60}:{seconds % 60:02}"


def plural(number, one, few, many):
    """1 день, 2 дня, 5 дней"""
    if number % 10 == 1 and number % 100 != 11:
        word = one
    elif number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        word = few
    else:
        word = many
    return f"{number} {word}"


def format_days(number):
    return plural(number, "день", "дня", "дней")


def format_coins(number):
    return plural(number, "монета", "монеты", "монет")

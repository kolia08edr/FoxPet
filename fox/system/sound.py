"""Короткие звуки из assets/sounds."""

import winsound

from fox.paths import ASSETS_DIR

SOUNDS_DIR = ASSETS_DIR / "sounds"


def play(name, flags=0):
    """Не ждёт конца звука. Если файла или звуковой карты нет, молчит."""
    try:
        winsound.PlaySound(
            str(SOUNDS_DIR / f"{name}.wav"),
            winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT | flags,
        )
    except RuntimeError:
        pass


def play_if_silent(name):
    """Для необязательных звуков: звук важного сообщения не обрывает."""
    play(name, winsound.SND_NOSTOP)

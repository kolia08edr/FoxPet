"""Создаёт временные звуки в assets/sounds. Их можно заменить своими WAV с теми же именами.

Запуск: .venv\\Scripts\\python.exe tools\\make_sounds.py
"""

import math
import struct
import sys
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).resolve().parent.parent / "assets" / "sounds"

# Ноты: (частота в герцах, длительность в секундах)
SOUNDS = {
    "quest": [(659, 0.09), (880, 0.18)],
    "level": [(523, 0.09), (659, 0.09), (784, 0.09), (1047, 0.28)],
    "coin": [(1319, 0.06), (1760, 0.16)],
    "reminder": [(587, 0.16), (494, 0.24)],
}
BELL = [(2637, 0.07), (3136, 0.32)]  # колокольчик на шее: тихий, чтобы не отвлекал


def tone(frequency, seconds, volume=6000):
    count = int(RATE * seconds)
    for index in range(count):
        t = index / RATE
        fade = min(1.0, index / 100) * math.exp(-4 * index / count)
        value = math.sin(2 * math.pi * frequency * t) + 0.3 * math.sin(4 * math.pi * frequency * t)
        yield int(value * fade * volume)


def main(redraw=False):
    OUT.mkdir(parents=True, exist_ok=True)
    sounds = {name: (notes, 6000) for name, notes in SOUNDS.items()} | {"bell": (BELL, 900)}
    for name, (notes, volume) in sounds.items():
        if (OUT / f"{name}.wav").exists() and not redraw:
            continue  # звук мог заменить человек
        samples = [sample for note in notes for sample in tone(*note, volume)]
        with wave.open(str(OUT / f"{name}.wav"), "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(RATE)
            file.writeframes(struct.pack(f"<{len(samples)}h", *samples))


if __name__ == "__main__":
    main("--redraw" in sys.argv)

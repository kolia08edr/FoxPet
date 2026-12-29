"""Рисует монетку, которую выкапывает питомец: assets/coin.png, четыре кадра 8x8.

Запуск: .venv\\Scripts\\python.exe tools\\make_coin.py
"""

import sys
from pathlib import Path

from PySide6.QtGui import QColor, QImage

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.make_sprites import COIN, PALETTE

SIZE = 8
OUT = ROOT / "assets" / "coin.png"
GLINTS = ((), ((3, 1), (2, 2)), ((5, 2), (4, 3), (3, 4)), ((6, 4), (5, 5)))  # блик бежит по кругу


def main(redraw=False):
    if OUT.exists() and not redraw:
        return  # рисунок мог поправить человек
    strip = QImage(SIZE * len(GLINTS), SIZE, QImage.Format.Format_ARGB32)
    strip.fill(0)
    for index, glint in enumerate(GLINTS):
        for y, row in enumerate(COIN):
            for x, color in enumerate(row):
                if color != ".":
                    color = "w" if (x, y) in glint else color
                    strip.setPixelColor(index * SIZE + x, y, QColor(PALETTE[color]))
    strip.save(str(OUT))


if __name__ == "__main__":
    main("--redraw" in sys.argv)

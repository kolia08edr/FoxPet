"""Загрузка спрайтов из assets/sprites (описание — в animations.json)."""

import json
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRegion, QTransform

from fox.core.items import Look
from fox.paths import ASSETS_DIR

SPRITES_DIR = ASSETS_DIR / "sprites"
ITEMS_DIR = ASSETS_DIR / "items"
SNOW = QColor("#ffffff")
SNOW_STEP = 8  # за четыре кадра сна снежинка пролетает весь домик, и круг замыкается
SNOWFLAKES = (
    (3, 18), (4, 28), (5, 7), (7, 22), (8, 12), (9, 1), (10, 17), (11, 26), (12, 9),
    (13, 4), (14, 14), (15, 23), (16, 30), (17, 7), (18, 19), (19, 11), (20, 2), (21, 25),
    (22, 15), (23, 6), (24, 29), (25, 12), (26, 21), (27, 3), (28, 16), (28, 26),
)
HOUSE_STATE = "sleep"  # домик виден, когда лисёнок спит


@dataclass
class Animation:
    right: list
    left: list
    frame_ms: int

    def frame(self, index, facing):
        frames = self.right if facing > 0 else self.left
        return frames[index % len(frames)]


def load_animations(size, look=Look()):
    """size — сторона кадра на экране в пикселях. Возвращает {состояние: Animation}."""
    meta = json.loads((SPRITES_DIR / "animations.json").read_text(encoding="utf-8"))
    source, base = meta["frame_size"], meta["head_base"]
    folder = SPRITES_DIR / look.form
    worn = [load_item(item) for item in (look.thing, look.hat) if item]
    house = load_item(look.house) if look.house else None
    mirror = QTransform().scale(-1, 1)
    result = {}
    for state, info in meta["states"].items():
        strip = QPixmap(str(folder / info["file"]))
        if strip.isNull() or strip.height() != source or strip.width() % source:
            raise ValueError(f"Спрайт {info['file']}: нужны кадры {source}x{source} в один ряд")
        right = []
        for index in range(strip.width() // source):
            frame = QPixmap(source, source)
            frame.fill(Qt.GlobalColor.transparent)
            painter = QPainter(frame)
            if house and state == HOUSE_STATE:
                painter.drawPixmap(0, 0, snowy(house, index) if look.snow else house)
            painter.drawPixmap(0, 0, strip, index * source, 0, source, source)
            heads = info["heads"]
            head = heads[min(index, len(heads) - 1)]
            for item in worn:
                painter.drawPixmap(head[0] - base[0], head[1] - base[1], item)
            painter.end()
            right.append(_enlarge(frame, size))
        result[state] = Animation(right, [f.transformed(mirror) for f in right], info["frame_ms"])
    return result


def snowy(house, index):
    """Домик под снегом: шапка на крыше и падающие снежинки, index — номер кадра.

    Снег рисуется только поверх самого домика. Прозрачные места остаются прозрачными,
    поэтому клики мимо домика проходят так же, как без снега.
    """
    source = house.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    image = source.copy()
    width, height = image.width(), image.height()

    def solid(x, y):
        return 0 <= x < width and 0 <= y < height and source.pixelColor(x, y).alpha() > 0

    for x in range(width):
        top = next((y for y in range(height) if solid(x, y)), height)
        # Тонкий флагшток и флаг снег не держат.
        if not all(solid(x, top + i) for i in range(5)) or not (solid(x - 1, top + 2) or solid(x + 1, top + 2)):
            continue
        for y in range(top + 1, top + 3 + (x // 3) % 2):  # контур крыши остаётся виден
            image.setPixelColor(x, y, SNOW)
    for x, start in SNOWFLAKES:
        y = (start + index * SNOW_STEP) % height
        if solid(x, y):
            image.setPixelColor(x, y, SNOW)
    return QPixmap.fromImage(image)


def load_item(item_id):
    pixmap = QPixmap(str(ITEMS_DIR / f"{item_id}.png"))
    if pixmap.isNull():
        raise ValueError(f"Нет картинки вещи: {item_id}.png")
    return pixmap


def item_icon(item_id, size):
    """Вещь без пустых полей, увеличенная в целое число раз."""
    pixmap = load_item(item_id)
    pixmap = pixmap.copy(QRegion(pixmap.mask()).boundingRect())
    longest = max(pixmap.width(), pixmap.height())
    return _enlarge(pixmap, longest * max(size // longest, 1))


def _enlarge(pixmap, size):
    return pixmap.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
    )

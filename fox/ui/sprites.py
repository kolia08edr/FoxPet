"""Загрузка спрайтов: у каждого вида своя папка в assets, описание — в её animations.json."""

import json
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QRegion, QTransform

from fox.core.i18n import tr
from fox.core.items import Look
from fox.paths import ASSETS_DIR

SPRITES_DIR = ASSETS_DIR / "sprites"  # лисьи рисунки
ITEMS_DIR = ASSETS_DIR / "items"
SOUVENIRS_DIR = ASSETS_DIR / "souvenirs"
SNOW = QColor("#ffffff")
SNOW_STEP = 8  # за четыре кадра сна снежинка пролетает весь домик, и круг замыкается
SNOWFLAKES = (
    (3, 18), (4, 28), (5, 7), (7, 22), (8, 12), (9, 1), (10, 17), (11, 26), (12, 9),
    (13, 4), (14, 14), (15, 23), (16, 30), (17, 7), (18, 19), (19, 11), (20, 2), (21, 25),
    (22, 15), (23, 6), (24, 29), (25, 12), (26, 21), (27, 3), (28, 16), (28, 26),
)
HOUSE_STATES = ("sleep", "grumble")  # домик виден, когда лисёнок спит или его разбудили


@dataclass
class Animation:
    right: list
    left: list
    frame_ms: int
    poses: int = 1  # сколько поз в полоске: у каждой одинаковое число кадров подряд

    def frame(self, index, facing, pose=0):
        frames = self.right if facing > 0 else self.left
        count = len(frames) // self.poses
        return frames[pose * count + index % count]


def load_animations(size, look=Look(), only=None):
    """size — сторона кадра на экране в пикселях. Возвращает {состояние: Animation}.

    only — одно состояние, если остальные не нужны.
    """
    sprites = ASSETS_DIR / look.body.sprites
    meta = json.loads((sprites / "animations.json").read_text(encoding="utf-8"))
    source, base = meta["frame_size"], meta["head_base"]
    folder = sprites / look.form
    worn = [
        (load_item(item), base[0] - shift[0], base[1] - shift[1])
        for item, shift in ((look.thing, look.body.thing_shift), (look.hat, look.body.hat_shift))
        if item
    ]
    house = load_item(look.house) if look.house else None
    mirror = QTransform().scale(-1, 1)
    result = {}
    states = meta["states"]
    if only:
        states = {name: states[name] for name in (only if only in states else "lounge",)}
    for state, info in states.items():
        strip = _load_strip(folder / info["file"], source)
        over = _load_strip(sprites / info["over"], source) if "over" in info else None
        right = []
        for index in range(strip.width() // source):
            frame = QPixmap(source, source)
            frame.fill(Qt.GlobalColor.transparent)
            painter = QPainter(frame)
            if house and state in HOUSE_STATES:
                painter.drawPixmap(0, 0, snowy(house, index) if look.snow else house)
            painter.drawPixmap(0, 0, strip, index * source, 0, source, source)
            heads = info["heads"]
            head = heads[min(index, len(heads) - 1)]
            for item, left, top in worn:
                painter.drawPixmap(head[0] - left, head[1] - top, item)
            if rolled := info.get("rolled", {}):  # кувыркается вместе с вещами
                painter.end()
                frame = _roll(frame, rolled[index])
                painter.begin(frame)
            if over:  # сердечки и звёздочки видны и поверх шапки
                painter.drawPixmap(0, 0, over, index * source, 0, source, source)
            painter.end()
            turned = index in info.get("turned", ())  # на этом кадре он развернулся
            right.append(_enlarge(frame.transformed(mirror) if turned else frame, size))
        result[state] = Animation(
            right, [f.transformed(mirror) for f in right], info["frame_ms"], info.get("poses", 1)
        )
    result.setdefault("rest", result.get("lounge"))  # отдыхает так же, как после игры с курсором
    return result


def _roll(frame, quarters):
    """Поворачивает кадр на столько четвертей оборота и опускает на пол."""
    if not quarters:
        return frame
    turned = frame.transformed(QTransform().rotate(90 * quarters))
    down = turned.height() - 1 - QRegion(turned.mask()).boundingRect().bottom()
    result = QPixmap(frame.size())
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.drawPixmap(0, down, turned)
    painter.end()
    return result


def portrait(body, size):
    """Первый кадр начального вида: для значков."""
    sprites = ASSETS_DIR / body.sprites
    strip = _load_strip(sprites / "stand.png", 32)
    return _enlarge(strip.copy(0, 0, strip.height(), strip.height()), size)


def _load_strip(path, source):
    strip = QPixmap(str(path))
    if strip.isNull() or strip.height() != source or strip.width() % source:
        raise ValueError(tr("error.sprite", name=path.name, size=source))
    return strip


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
        raise ValueError(tr("error.no_item", name=item_id))
    return pixmap


def load_souvenir(souvenir_id):
    pixmap = QPixmap(str(SOUVENIRS_DIR / f"{souvenir_id}.png"))
    if pixmap.isNull():
        raise ValueError(tr("error.no_souvenir", name=souvenir_id))
    return pixmap


def load_coin(size):
    """Кадры монетки, size — сторона на экране в пикселях."""
    strip = _load_strip(ASSETS_DIR / "coin.png", 8)
    return [_enlarge(strip.copy(x, 0, 8, 8), size) for x in range(0, strip.width(), 8)]


def item_icon(item_id, size):
    return _icon(load_item(item_id), size)


def souvenir_icon(souvenir_id, size):
    return _icon(load_souvenir(souvenir_id), size)


def _icon(pixmap, size):
    """Рисунок без пустых полей, увеличенный в целое число раз."""
    pixmap = pixmap.copy(QRegion(pixmap.mask()).boundingRect())
    longest = max(pixmap.width(), pixmap.height())
    return _enlarge(pixmap, longest * max(size // longest, 1))


def _enlarge(pixmap, size):
    return pixmap.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
    )

"""Рисует временные спрайты лисёнка в assets/sprites.

В самой папке — начальный вид, в подпапках «навык_ступень» — формы эволюции.

Каждое состояние — одна PNG-полоска: кадры 32x32 идут слева направо.
Лисёнок смотрит вправо, лапы стоят на нижней строке кадра.

Запуск: .venv\\Scripts\\python.exe tools\\make_sprites.py
"""

import json
from pathlib import Path

from PySide6.QtGui import QColor, QImage

SIZE = 32
HEAD_BASE = (8, 11)  # где голова на рисунках вещей: вещь сдвигается вслед за головой
OUT = Path(__file__).resolve().parent.parent / "assets" / "sprites"

PALETTE = {
    "a": "#fff3e0",  # кончик хвоста
    "e": "#5b3329",  # уши внутри
    "k": "#3a2130",  # контур
    "o": "#ea7a2c",  # шерсть
    "d": "#c4581f",  # тень шерсти
    "l": "#f9a552",  # свет на шерсти
    "w": "#fff3e0",  # белая шерсть
    "g": "#ecd2b0",  # тень белой шерсти
    "b": "#5b3329",  # носочки
    "p": "#f59a93",  # румянец и язык
    "z": "#7fa8e8",  # «z» во сне
    "t": "#6fc3f2",  # слеза
    "y": "#ffd84d",  # искры радости
    "r": "#3f7d6b",  # обложка книги
    "s": "#b9a78c",  # строчки в книге
}

HEAD = [
    "..kk........kk..",
    ".kook......kook.",
    ".kobok....kobok.",
    ".kobbokkkkobbok.",
    ".kooooollooooook"[:15] + ".",
    "koooollllllooook",
    "kooooollllooooook"[:15] + "k",
    "kooooooooooooook",
    "kooooooooooooook",
    "kwwooooooooooowk",
    "kwwwwooooowwwwwk",
    ".kwwwwwwwwwwwwk.",
    "..kkwwwwwwwwkk..",
    "....kkkkkkkk....",
]

HEAD_SAD = [
    "................",
    "................",
    "................",
    "....kkkkkkkk....",
    ".kkkoollllookkk.",
    "kookollllllokook",
    "kobbkollllokbbok",
    "kobkooooooookbok",
    ".kkooooooooookk.",
] + HEAD[9:]

BODY = [
    "...kkkkkkkkkk..",
    ".kkoollllooook.",
    "koooooooooowwk.",
    "kooooooooowwwwk",
    "kooooooooowwwwk",
    "kdoooooooowwwgk",
    ".kddoooooowwgk.",
    "..kkkkkkkkkkk..",
]

TAIL_UP = [
    "...kkk....",
    "..kwwwk...",
    ".kwwwwwk..",
    ".kwwwook..",
    ".kooooook.",
    ".koooooook",
    ".kdoooooook"[:10],
    "..kdoooooo",
    "...kkddooo",
    ".....kkkkk",
]

TAIL_SWAY = [
    "..........",
    ".kkkk.....",
    "kwwwwk....",
    "kwwwwwk...",
    "kwwwooook.",
    ".koooooook",
    ".kdooooooo",
    "..kdoooooo",
    "...kkddooo",
    ".....kkkkk",
]

TAIL_DOWN = [
    ".....kkkkk",
    "...kkooooo",
    "..kooooooo",
    ".kooooodkk",
    "kwwooodk..",
    "kwwwwdk...",
    "kwwwwk....",
    ".kkkk.....",
]

LEG = ["kook", "kbbk", "kbbk", "kkkk"]
LEG_FAR = ["kddk", "kddk", "kbbk", "kkkk"]
PAW = ["kkkkkkk", "oookbbk", "kkkkkkk"]  # вытянутая вперёд лапа
PAW_LONG = ["kkkkkkkkkkkk", "ooooooookbbk", "kkkkkkkkkkkk"]

SIT = [
    "..kkkkkkkk..",
    ".kooowwoook.",
    ".koowwwwook.",
    "kooowwwwoook",
    "koodwwwwdook",
    "koodwwwwdook",
    "kdokbbbbkodk",
    ".kkkbbbbkkk.",
]

CURL = [
    "........kkkkkkkk........",
    ".....kkkoollllookkk.....",
    "...kkoooooooooooooookk..",
    "..koooooooooooooooooook.",
    ".koooooooooooooooooooook",
    ".kdooooooooooooooooooook",
    "kddoooooooooooooooooooook"[:24],
    "kdddooooooooooooooooooook"[:23] + "k",
    ".kddddoooooooooooooooodk",
    "..kkkkkkkkkkkkkkkkkkkkk.",
]

TAIL_WRAP = [
    "....kkkkkkkkkkk.",
    "..kkooooooooowwk",
    ".kooooooooowwwwk",
    ".kddooooodwwwwk.",
    "..kkkkkkkkkkkk..",
]

BOOK = [
    ["kkkkkkkkkkkk", "kwwwwkkwwwwk", "kwsswkkwsswk", "kwwwwkkwwwwk", "krrrrrrrrrrk", "kkkkkkkkkkkk"],
    ["kkkkkkkwkkkk", "kwwwwkwkwwwk", "kwsswkwksswk", "kwwwwkkwwwwk", "krrrrrrrrrrk", "kkkkkkkkkkkk"],
]


HEAD = [row.replace("b", "e") for row in HEAD]
HEAD_SAD = [row.replace("b", "e") for row in HEAD_SAD]
TAIL_UP, TAIL_SWAY, TAIL_DOWN, TAIL_WRAP = (
    [row.replace("w", "a") for row in tail] for tail in (TAIL_UP, TAIL_SWAY, TAIL_DOWN, TAIL_WRAP)
)

# Формы эволюции: главный навык -> (кончик хвоста, уши и носочки).
ACCENTS = {
    "intellect": ("#7dbbff", "#2f5fb3"),
    "creativity": ("#f59adb", "#9c3a88"),
    "order": ("#7fe3b4", "#23805c"),
    "health": ("#ffdc6b", "#a8730f"),
}


class Style:
    """Что рисуем сейчас: цвета и ступень (1 — малыш, 2 — цветной, 3 — два хвоста)."""

    colors = PALETTE
    stage = 1


class Frame:
    head = None

    def __init__(self):
        self.image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
        self.image.fill(0)

    def dot(self, x, y, color):
        if 0 <= x < SIZE and 0 <= y < SIZE:
            self.image.setPixelColor(x, y, QColor(Style.colors[color]))

    def put(self, rows, x, y):
        for dy, row in enumerate(rows):
            for dx, color in enumerate(row):
                if color != ".":
                    self.dot(x + dx, y + dy, color)


def face(frame, x, y, eyes="open", mouth="shut"):
    """Мордочка сдвинута вправо: лисёнок смотрит в сторону движения."""
    frame.head = (x, y)
    if Style.stage == 3:
        frame.put([".aa.", "aeea", ".aa."], x + 6, y + 4)
    left, right = x + 4, x + 11
    if eyes == "open":
        for eye in (left, right):
            frame.put(["kk", "kk", "kk"], eye, y + 6)
            frame.dot(eye + 1, y + 6, "w")
    elif eyes == "down":
        for eye in (left, right):
            frame.put(["kk", "kk"], eye, y + 8)
    elif eyes == "closed":
        for eye in (left, right):
            frame.put(["kkk"], eye - 1, y + 8)
    elif eyes == "happy":
        for eye in (left, right):
            frame.put([".k.", "k.k"], eye - 1, y + 7)
    frame.dot(x + 2, y + 9, "p")
    frame.dot(x + 14, y + 9, "p")
    frame.put(["kk"], x + 8, y + 9)
    if mouth == "open":
        frame.put(["kkkk", "kppk", "kppk", ".kk."], x + 7, y + 10)
    elif mouth == "half":
        frame.put(["kppk", ".kk."], x + 7, y + 10)
    elif mouth == "smile":
        frame.put(["k..k", ".kk."], x + 7, y + 10)


def standing(legs=(0, 0, 0, 0), bob=0, tail=TAIL_UP, eyes="open", mouth="shut", lift=0):
    """legs — сдвиг лап (ближняя и дальняя сзади, затем спереди), lift — высота прыжка."""
    frame = Frame()
    base = -lift
    if Style.stage == 3:
        frame.put(TAIL_SWAY if tail is TAIL_UP else TAIL_UP, 5, 11 + bob + base)
    frame.put(tail, 0, 15 + bob + base)
    for x, near, far in ((9, legs[0], legs[1]), (18, legs[2], legs[3])):
        frame.put(LEG_FAR, x + far, 28 + base)
        frame.put(LEG, x + near, 28 + base)
    frame.put(BODY, 8, 21 + bob + base)
    frame.put(HEAD, 15, 9 + bob + base)
    face(frame, 15, 9 + bob + base, eyes, mouth)
    return frame


def sitting(eyes="open", mouth="shut", head=HEAD, drop=0, tail=TAIL_DOWN):
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 1, 18)
    frame.put(tail, 2, 24 if tail is TAIL_DOWN else 21)
    frame.put(SIT, 10, 24)
    frame.put(head, 8, 11 + drop)
    face(frame, 8, 11 + drop, eyes, mouth)
    return frame


def sleeping(breath, zs):
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 3, 15)
    frame.put(CURL, 3, 22 - breath)
    if breath:
        frame.put([CURL[-2], CURL[-1]], 3, 30)
    frame.put(HEAD, 14, 17)
    face(frame, 14, 17, "closed")
    frame.put(TAIL_WRAP, 3, 27)
    for x, y in zs:
        frame.put(["zzzz", "..z.", ".z..", "zzzz"], x, y)
    return frame


def studying(page, eyes):
    frame = sitting(eyes, drop=0)
    frame.put(BOOK[page], 11, 26)
    return frame


def pouncing(lift):
    """Прыжок за курсором: передние лапы вытянуты вперёд."""
    frame = standing((-2, 1, 0, 0), tail=TAIL_SWAY, mouth="smile", lift=lift)
    for y in (24, 26):
        frame.put(PAW, 23, y - lift)
    return frame


def stretching(depth, eyes="closed", mouth="shut"):
    """Потягивается: зад вверху, передние лапы и голова тянутся вперёд и вниз."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_SWAY, 5, 9)
    frame.put(TAIL_UP, 0, 13)
    frame.put(LEG_FAR, 10, 28)
    frame.put(LEG, 8, 28)
    for column in range(len(BODY[0])):  # спина наклонена, поэтому столбцы сдвигаются вниз
        slope = column * depth // len(BODY[0])
        frame.put([row[column] for row in BODY], 8 + column, 20 + slope)
    for dy in (-1, 0):  # дальняя лапа чуть выше ближней
        frame.put(PAW_LONG, 19 - dy, 29 + dy)
    frame.put(HEAD, 15, 11 + depth)
    face(frame, 15, 11 + depth, eyes, mouth)
    return frame


def happy(lift, sparks):
    frame = standing((0, 0, 0, 0), tail=TAIL_SWAY if lift else TAIL_UP, eyes="happy", mouth="smile", lift=lift)
    for x, y in sparks:
        frame.put([".y.", "yyy", ".y."], x, y)
    return frame


def sad(tear):
    frame = sitting("down", head=HEAD_SAD, drop=2)
    if tear is not None:
        frame.put(["t", "t"], 12, 23 + tear)
    return frame


def build_states():
    return {
    "stand": ([
        standing(), standing(tail=TAIL_SWAY), standing(), standing(tail=TAIL_SWAY, eyes="closed"),
    ], 450),
    "walk": ([
        standing((-2, 2, -2, 2)), standing(bob=-1), standing((2, -2, 2, -2), tail=TAIL_SWAY),
        standing(bob=-1, tail=TAIL_SWAY),
    ], 130),
    "sleep": ([
        sleeping(0, []), sleeping(0, [(24, 12)]), sleeping(1, [(24, 11), (28, 6)]), sleeping(1, [(27, 6)]),
    ], 800),
    "study": ([
        studying(0, "down"), studying(0, "down"), studying(0, "closed"), studying(1, "down"),
    ], 700),
    "yawn": ([
        sitting("open"), sitting("closed", "half"), sitting("closed", "open"),
        sitting("closed", "open"), sitting("closed", "half"), sitting("closed"),
    ], 280),
    "happy": ([
        happy(0, []), happy(3, [(3, 6)]), happy(5, [(3, 6), (9, 1)]), happy(3, [(9, 1)]),
    ], 130),
    "catch": ([
        standing(bob=2), standing(bob=2, tail=TAIL_SWAY), pouncing(3), pouncing(5),
    ], 150),
    "stretch": ([
        standing(), stretching(2, "open"), stretching(4), stretching(4, mouth="half"),
        stretching(4, mouth="open"), stretching(4, mouth="half"), stretching(2), standing(),
    ], 350),
    "sad": ([sad(None), sad(0), sad(2), sad(4)], 600),
    }


def save_strips(folder):
    """Сохраняет все анимации текущего вида и возвращает их описание."""
    folder.mkdir(parents=True, exist_ok=True)
    meta = {}
    for name, (frames, frame_ms) in build_states().items():
        strip = QImage(SIZE * len(frames), SIZE, QImage.Format.Format_ARGB32)
        strip.fill(0)
        for index, frame in enumerate(frames):
            for y in range(SIZE):
                for x in range(SIZE):
                    strip.setPixelColor(index * SIZE + x, y, frame.image.pixelColor(x, y))
        strip.save(str(folder / f"{name}.png"))
        meta[name] = {
            "file": f"{name}.png", "frame_ms": frame_ms, "heads": [frame.head for frame in frames],
        }
    return meta


def main():
    states = save_strips(OUT)
    for skill, (light, dark) in ACCENTS.items():
        for Style.stage in (2, 3):
            Style.colors = {**PALETTE, "a": light, "e": dark}
            if Style.stage == 3:
                Style.colors["b"] = dark
            save_strips(OUT / f"{skill}_{Style.stage}")
    meta = {"frame_size": SIZE, "head_base": HEAD_BASE, "states": states}
    (OUT / "animations.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()

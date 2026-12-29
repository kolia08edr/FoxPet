"""Рисует временные спрайты лисёнка в assets/sprites.

В самой папке — начальный вид, в подпапках «навык_ступень» — формы эволюции.

Каждое состояние — одна PNG-полоска: кадры 32x32 идут слева направо.
Лисёнок смотрит вправо, лапы стоят на нижней строке кадра.

Запуск: .venv\\Scripts\\python.exe tools\\make_sprites.py
Готовые рисунки не трогает, дорисовывает только недостающие. Ключ --redraw перерисовывает все,
а --redraw catch stalk — только эти состояния.
"""

import argparse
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
    "h": "#ee4f6b",  # сердечки
    "i": "#ffb3bd",  # блик на сердечке
    "u": "#d9c7ad",  # пыль
    "m": "#d8433f",  # знак ворчания
    "n": "#8a5a3c",  # земля
    "N": "#a9744f",  # земля светлее
    "v": "#9b7bf2",  # крылья бабочки
    "V": "#d3c4ff",
    "Y": "#d99a1c",  # тень на золоте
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

# Висит за шкирку: туловище и хвост видны спереди.
HANG_BODY = [
    "kooowwwwoook",
    "kooowwwwoook",
    "kooowwwwoook",
    "kooowwwwoook",
    "koooowwooook",
    "kdoooooooodk",
    ".kddooooddk.",
    "..kkkkkkkk..",
]
HANG_PAW = ["koook", "kbbbk", "kbbbk", ".kkk."]
HANG_LEG = ["koook", "koook", "koook", "kbbbk", "kbbbk", ".kkk."]
HANG_TAIL = [
    "..kkk.",
    ".koook",
    ".koook",
    "kooook",
    "kooodk",
    "kwoowk",
    "kwwwwk",
    ".kwwk.",
    "..kk..",
]

# Летит, растопырив лапы: вид спереди.
FLY_BODY = [
    "..kkkkkkkkkkkk..",
    ".kooowwwwwwoook.",
    "koooowwwwwwooook",
    "koooowwwwwwooook",
    ".kdoowwwwwwoodk.",
    "..kddoooooddk..",
    "...kkkkkkkkkk...",
]
FLY_ARM = [  # левая передняя лапа, правая — её отражение
    ".kkk....",
    "kbbbkkk.",
    "kbbboook",
    ".kkboooo",
    "...kkkoo",
]
FLY_LEG = [
    "....kkooo",
    "..kkooook",
    ".kbbook..",
    "kbbbkk...",
    "kbbbk....",
    ".kkk.....",
]

HEART = [".h.h.", "hihhh", "hhhhh", ".hhh.", "..h.."]
HEART_SMALL = ["h.h", "hhh", ".h."]
STAR = [".y.", "ywy", ".y."]
GRUMBLE = ["m.m", ".m.", "m.m"]
NOTE = ["..kk", "..k.", "kkk.", "kkk."]
NOTES = [".kkkk", ".k..k", "kk.kk", "kk.kk"]
PUFF = [".uw", "uwwu", ".uw"]
BUTTERFLY = (["vv.vv", "vVkVv", ".vkv."], [".v.v.", ".VkV.", "..k.."])  # крылья раскрыты, сложены


# Уши торчком: рисунок на две строки выше обычной головы.
HEAD_ALERT = ["..kk........kk..", ".kook......kook.", ".kobk......kbok."] + HEAD[1:]
TAIL_LOW = [  # хвост стелется по земле, кончик подрагивает
    "..kkkkkkkk",
    ".kwwoooooo",
    "kwwwoooooo",
    ".kwwoodddd",
    "..kkkkkkkk",
]
TAIL_LOW_FLICK = [
    ".kk.......",
    "kwwkkkkkkk",
    "kwwwoooooo",
    ".kwwoooooo",
    "..kkoodddd",
    "....kkkkkk",
]
BANG = ["kkkk", "kyyk", "kyyk", "kyyk", "kkkk", "kyyk", "kkkk"]  # знак над головой
WHAT = [".kkkk.", "kyyyyk", "kykkyk", ".kkyyk", ".kyyk.", ".kkkk.", ".kyyk.", ".kkkk."]
DOTS = ["kkkkkkk", "kwkwkwk", "kkkkkkk"]
SPARK = ["..y..", "..y..", "yywyy", "..y..", "..y.."]
PACK = [  # рюкзачок со скатанным ковриком
    ".kkkkkk.",
    "kNnNnNnk",
    "kkkkkkkk",
    "krrrrrrk",
    "krwwwwrk",
    "krrrrrrk",
    "krrrrrrk",
    ".kkkkkk.",
]

HEAD, HEAD_ALERT = ([row.replace("b", "e") for row in head] for head in (HEAD, HEAD_ALERT))
HEAD_SAD = [row.replace("b", "e") for row in HEAD_SAD]
TAIL_UP, TAIL_SWAY, TAIL_DOWN, TAIL_WRAP, HANG_TAIL, TAIL_LOW, TAIL_LOW_FLICK = (
    [row.replace("w", "a") for row in tail]
    for tail in (TAIL_UP, TAIL_SWAY, TAIL_DOWN, TAIL_WRAP, HANG_TAIL, TAIL_LOW, TAIL_LOW_FLICK)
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

    def lean(self, amount, pivot):
        """Наклоняет всё, что ниже строки pivot: чем ниже строка, тем дальше она сдвинута."""
        source = self.image.copy()
        self.image.fill(0)
        for y in range(SIZE):
            shift = round(amount * max(y - pivot, 0))
            for x in range(SIZE):
                if 0 <= x - shift < SIZE:
                    self.image.setPixelColor(x, y, source.pixelColor(x - shift, y))


def mirrored(rows):
    return [row[::-1] for row in rows]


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
    elif eyes == "wide":
        for eye in (left, right):
            frame.put(["kkk", "kkw", "kkk", "kkk"], eye - 1, y + 5)
    elif eyes == "up":
        for eye in (left, right):
            frame.put(["kww", "kkw", "kkk", "kkk"], eye - 1, y + 4)
    elif eyes == "down":
        for eye in (left, right):
            frame.put(["kk", "kk"], eye, y + 8)
    elif eyes == "closed":
        for eye in (left, right):
            frame.put(["kkk"], eye - 1, y + 8)
    elif eyes == "happy":
        for eye in (left, right):
            frame.put([".k.", "k.k"], eye - 1, y + 7)
    elif eyes == "stars":
        for eye in (left, right):
            frame.put(["kykk", "yyyk", "kykk"], eye - 1, y + 6)
    elif eyes == "grumpy":  # приоткрыты, брови сдвинуты
        frame.put(["kk.", ".kk", ".wk"], left - 1, y + 6)
        frame.put([".kk", "kk.", "wk."], right - 1, y + 6)
    frame.dot(x + 2, y + 9, "p")
    frame.dot(x + 14, y + 9, "p")
    frame.put(["kk"], x + 8, y + 9)
    if mouth == "open":
        frame.put(["kkkk", "kppk", "kppk", ".kk."], x + 7, y + 10)
    elif mouth == "half":
        frame.put(["kppk", ".kk."], x + 7, y + 10)
    elif mouth == "smile":
        frame.put(["k..k", ".kk."], x + 7, y + 10)


def standing(legs=(0, 0, 0, 0), bob=0, tail=TAIL_UP, eyes="open", mouth="shut", lift=0,
             pack=False):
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
    if pack:
        frame.put(PACK, 8, 14 + bob + base)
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
    """Прыжок за бабочкой: передние лапы вытянуты вперёд."""
    frame = standing((-2, 1, 0, 0), tail=TAIL_SWAY, mouth="smile", lift=lift)
    for y in (24, 26):
        frame.put(PAW, 23, y - lift)
    return frame


def alert(up, bob=0, tail=TAIL_UP):
    """Заметил курсор: вытянулся, уши торчком. up — смотрит вверх."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_SWAY if tail is TAIL_UP else TAIL_UP, 5, 11)
    frame.put(tail, 0, 15)
    for x in (9, 18):
        frame.put(LEG_FAR, x, 28)
        frame.put(LEG, x, 28)
    frame.put(BODY, 8, 21)
    x, y = 15 - up, 9 - bob
    frame.put(HEAD_ALERT, x, y - 2)
    face(frame, x, y, "up" if up else "wide")
    return frame


def stalking(step, up):
    """Крадётся: живот у самой земли, хвост стелется."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_LOW if step % 2 else TAIL_LOW_FLICK, 2, 20)
    frame.put(TAIL_LOW_FLICK if step % 2 else TAIL_LOW, 0, 24 if step % 2 else 25)
    move = (-2, 0, 2, 0)[step]
    for x, near in ((9, move), (18, -move)):
        frame.put(LEG_FAR, x - near, 28)
        frame.put(LEG, x + near, 28)
    frame.put(BODY, 8, 23 + step % 2)
    frame.put(HEAD, 15, 15 + step % 2 - 2 * up)
    face(frame, 15, 15 + step % 2 - 2 * up, "up" if up else "wide")
    return frame


def poising(wiggle, up):
    """Припал на передние лапы и виляет задом: сейчас прыгнет."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_SWAY if wiggle > 0 else TAIL_UP, 5 + wiggle, 10)
    frame.put(TAIL_UP if wiggle > 0 else TAIL_SWAY, wiggle, 13)
    frame.put(LEG_FAR, 10, 28)
    frame.put(LEG, 8, 28)
    for column in range(len(BODY[0])):
        frame.put([row[column] for row in BODY], 8 + wiggle + column, 20 + column * 4 // 15)
    for dy in (-1, 0):
        frame.put(PAW, 23 - dy, 29 + dy)
    frame.put(HEAD, 15, 16 - 2 * up)
    face(frame, 15, 16 - 2 * up, "up" if up else "wide")
    return frame


def leaping(slope, body, head, tail, hind, fore, eyes="wide", mouth="smile"):
    """Прыжок «мышкуя». slope — насколько перед ниже зада, остальное — где что нарисовать."""
    frame = Frame()
    rows, x, y = tail
    if Style.stage == 3:
        frame.put(TAIL_SWAY if rows is TAIL_UP else TAIL_UP, x + 5, y)
    frame.put(rows, x, y)
    for x, y in hind:
        frame.put(LEG, x, y)
    for column in range(len(BODY[0])):
        frame.put([row[column] for row in BODY], body[0] + column, body[1] + column * slope // 15)
    for x, y in fore:
        frame.put(["kook", "kook", "kbbk", "kbbk", "kkkk"] if slope > 0 else PAW, x, y)
    frame.put(HEAD, *head)
    face(frame, *head, eyes, mouth)
    return frame


def flopped(eyes, dust=(), lift=0):
    """Плюхнулся на живот, лапы в стороны."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 4, 15)
    frame.put(TAIL_SWAY, 0, 18)
    for x in (4, 25):
        frame.put(["kkkkkk", "kbbook" if x < 9 else "koobbk", "kkkkkk"], x, 29)
    frame.put(BODY, 7, 24)
    frame.put(HEAD, 13, 18 - lift)
    face(frame, 13, 18 - lift, eyes, "half")
    for x, y in dust:
        frame.put(PUFF, x, y)
    return frame


def lounging(eyes, tail=TAIL_WRAP, drop=0):
    """Лёг, но голову не опустил."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 3, 15)
    frame.put(CURL, 3, 22)
    frame.put(HEAD, 14, 13 + drop)
    face(frame, 14, 13 + drop, eyes, "smile")
    frame.put(tail, 3, 27)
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


def hanging(pose, kick, eyes="open", mouth="shut"):
    """pose — от -2 (лапы отстают) до 2 (лапы вынесло вперёд), kick — какой лапкой дрыгает."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(mirrored(HANG_TAIL), 21, 20 + kick)
    frame.put(HANG_TAIL, 5, 21 - kick)
    for x, up in ((10, kick), (17, 1 - kick)):
        frame.put(HANG_LEG, x, 26 - up * 2)
    frame.put(HANG_BODY, 10, 18)
    for x, up in ((9, 1 - kick), (18, kick)):
        frame.put(HANG_PAW, x, 19 - up)
    frame.lean(pose * 0.17, 17)
    frame.put(HEAD, 8, 4)
    face(frame, 8, 4, eyes, mouth)
    return frame


def hang_poses(*looks):
    """Все наклоны подряд, у каждого — одни и те же кадры."""
    return [hanging(pose, kick, *look) for pose in range(-2, 3) for kick, *look in looks]


def flying(flap):
    frame = Frame()
    if Style.stage == 3:
        frame.put(mirrored(TAIL_SWAY if flap else TAIL_UP), 21, 3)
    frame.put(TAIL_UP if flap else TAIL_SWAY, 1, 3)
    for rows, y in ((FLY_ARM, 16 - flap), (FLY_LEG, 24)):
        frame.put(rows, 1, y)
        frame.put(mirrored(rows), 31 - len(rows[0]), y)
    frame.put(FLY_BODY, 8, 20)
    frame.put(HEAD, 8, 7 + flap)
    face(frame, 8, 7 + flap, "open", "open")
    return frame


def shaking(side, dust=(), bob=0, eyes="closed", mouth="shut"):
    """Отряхивается: голова и туловище ходят из стороны в сторону, лапы стоят."""
    frame = Frame()
    tails = (TAIL_SWAY, TAIL_UP) if side > 0 else (TAIL_UP, TAIL_SWAY)
    if Style.stage == 3:
        frame.put(tails[1], 5, 11 + bob)
    frame.put(tails[0], 0, 15 + bob)
    for x in (9, 18):
        frame.put(LEG_FAR, x, 28)
        frame.put(LEG, x, 28)
    frame.put(BODY, 8 + side, 21 + bob)
    frame.put(HEAD, 15 + side, 9 + bob)
    face(frame, 15 + side, 9 + bob, eyes, mouth)
    for x, y in dust:
        frame.put(["uu", "uu"], x, y)
    return frame


def dizzy(sway):
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 1, 18)
    frame.put(TAIL_DOWN, 2, 24)
    frame.put(SIT, 10, 24)
    frame.put(HEAD, 8 + sway, 12)
    face(frame, 8 + sway, 12, "stars", "half")
    return frame


def petted(squash):
    """Жмурится и подставляет голову."""
    return sitting("happy", "smile", drop=2 + squash, tail=TAIL_DOWN)


def grumbling(lift, eyes, mouth="shut"):
    """Приподнял голову, поворчал и свернулся обратно."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP, 3, 15)
    frame.put(CURL, 3, 22)
    frame.put(HEAD, 14, 17 - lift)
    face(frame, 14, 17 - lift, eyes, mouth)
    frame.put(TAIL_WRAP, 3, 27)
    return frame


def chasing(step, reach=0, mouth="open"):
    """Хвост перед самым носом: туловище развёрнуто, а голова смотрит назад, на хвост."""
    frame = Frame()
    tail = mirrored(TAIL_UP if step else TAIL_SWAY)
    if Style.stage == 3:
        frame.put(mirrored(TAIL_SWAY if step else TAIL_UP), 19, 11)
    for x, near in ((9, 1 - 2 * step), (18, 2 * step - 1)):
        frame.put(LEG_FAR, x - near, 28)
        frame.put(LEG, x + near, 28)
    frame.put(mirrored(BODY), 9, 21 - step)
    frame.put(tail, 22, 14 + step)
    frame.put(HEAD, 6 + reach, 11 + step)
    face(frame, 6 + reach, 11 + step, "open", mouth)
    for x, y in ((1, 29), (4, 27)) if step else ((29, 29), (27, 27)):
        frame.put(["uu", "uu"], x, y)
    return frame


def digging(step, pile, eyes="down", mouth="shut"):
    """Зад кверху, передние лапы по очереди гребут землю под себя."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP if step else TAIL_SWAY, 5, 8)
    frame.put(TAIL_SWAY if step else TAIL_UP, 0, 12)
    frame.put(LEG_FAR, 10, 28)
    frame.put(LEG, 8, 28)
    for column in range(len(BODY[0])):  # как в stretching: спина наклонена вперёд
        frame.put([row[column] for row in BODY], 8 + column, 20 + column * 3 // len(BODY[0]))
    frame.put(LEG_FAR, 20 + 2 * step, 28 - step)
    frame.put(LEG, 21 - 2 * step, 27 + step)
    frame.put(HEAD, 15, 13 + step)
    face(frame, 15, 13 + step, eyes, mouth)
    for y, (left, right) in zip((31, 30, 29), ((23, 32), (25, 31), (27, 30))[:pile]):
        for x in range(left, right):
            frame.dot(x, y, "N" if (x + y) % 3 == 0 else "n")
    return frame


def sneezing(shift, drop, eyes, mouth="shut"):
    """Стоит, а голова запрокидывается (shift < 0) и резко кивает вперёд."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_UP if shift > 0 else TAIL_SWAY, 5, 11)
    frame.put(TAIL_SWAY if shift > 0 else TAIL_UP, 0, 15)
    for x in (9, 18):
        frame.put(LEG_FAR, x, 28)
        frame.put(LEG, x, 28)
    frame.put(BODY, 8, 21 + (shift > 0))
    frame.put(HEAD, 15 + shift, 9 + drop)
    face(frame, 15 + shift, 9 + drop, eyes, mouth)
    return frame


def nodding(drop, eyes="happy", tail=TAIL_UP):
    """Качает головой в такт, лапы и туловище стоят."""
    frame = Frame()
    if Style.stage == 3:
        frame.put(TAIL_SWAY if tail is TAIL_UP else TAIL_UP, 5, 11)
    frame.put(tail, 0, 15)
    for x in (9, 18):
        frame.put(LEG_FAR, x, 28)
        frame.put(LEG, x, 28)
    frame.put(BODY, 8, 21)
    frame.put(HEAD, 15, 9 + drop)
    face(frame, 15, 9 + drop, eyes, "smile")
    return frame


def running(step):
    return (
        standing((-2, 2, -2, 2)), standing(bob=-1), standing((2, -2, 2, -2), tail=TAIL_SWAY),
        standing(bob=-1, tail=TAIL_SWAY),
    )[step % 4]


def effect(*marks):
    """Кадр поверх лисёнка и его вещей: сердечки, звёздочки. marks — (рисунок, x, y)."""
    frame = Frame()
    for rows, x, y in marks:
        frame.put(rows, x, y)
    return frame


def flop_effects():
    puffs = [effect((PUFF, 0, 27), (mirrored(PUFF), 29, 27)), effect((PUFF, 0, 25), (mirrored(PUFF), 29, 25))]
    return puffs + [effect()] * 3 + [effect((WHAT, 23, 1))] * 6 + [effect()]


def hunt_effects():
    """Знаки над головой, одинаковые у всех видов: рисунков столько же, сколько в сценах."""
    bang = [effect(), *(effect((BANG, 21, y)) for y in (1, 0, 0, 0))]
    spark = [
        effect((SPARK, 1, 3), (STAR, 27, 6)), effect((STAR, 2, 4), (SPARK, 26, 2)),
        effect((STAR, 5, 1), (STAR, 28, 9)), effect((SPARK, 0, 8), (STAR, 25, 1)),
    ]
    sigh = [effect()] * 4 + [effect((DOTS, 24, 4))] * 2
    return {
        "notice": bang * 2, "proud": spark * 4, "flop": flop_effects(), "watch": sigh * 2,
    }


COIN = [
    "..kkkk..", ".kyyyyk.", "kywyyyYk", "kwyYYyYk", "kyyYYyYk", "kyyyyyYk", ".kYYYYk.", "..kkkk..",
]
CHEST = [  # сундучок дня: закрыт
    ".kkkkkkkkkkkkkk.",
    "kNNYNNNNNNNNYNNk",
    "kNnYnnnnnnnnYnnk",
    "knnYnnnnnnnnYnnk",
    "kkkkkkkyykkkkkkk",
    "kYYYYYYkkYYYYYYk",
    "kNNYNNNyyNNNYNNk",
    "knnYnnnnnnnnYnnk",
    "knnYnnnnnnnnYnnk",
    "kkkkkkkkkkkkkkkk",
]
CHEST_OPEN = [  # крышка откинута, внутри золото
    ".kkkkkkkkkkkkkk.",
    "knnYnnnnnnnnYnnk",
    "kddYddddddddYddk",
    "kkkkkkkkkkkkkkkk",
    "kyywyyYyywyyyYyk",
    "kYyyyYyyyyYywyyk",
    "kkkkkkkkkkkkkkkk",
    "kNNYNNNyyNNNYNNk",
    "knnYnnnnnnnnYnnk",
    "knnYnnnnnnnnYnnk",
    "kkkkkkkkkkkkkkkk",
]
COIN_AT = 23, 24  # где монетка лежит в последних кадрах «find»: туда же программа кладёт настоящую


def daily_effects():
    """Сундук и монетка, одинаковые у всех видов."""
    shut = [effect((CHEST, 8, 22)), effect((CHEST, 8, 22), (STAR, 26, 17)),
            effect((CHEST, 8, 22)), effect((CHEST, 8, 22), (STAR, 3, 19))]
    gold = [
        effect((CHEST, 8, 21)), effect((CHEST_OPEN, 8, 21)),
        effect((CHEST_OPEN, 8, 21), (COIN, 3, 12), (COIN, 21, 14)),
        effect((CHEST_OPEN, 8, 21), (COIN, 0, 5), (COIN, 24, 7), (STAR, 14, 3)),
        effect((CHEST_OPEN, 8, 21), (COIN, 0, 9), (COIN, 24, 11), (STAR, 4, 1), (STAR, 26, 2)),
        *(effect((CHEST_OPEN, 8, 21), (STAR, x, y), (STAR, 28 - x, 12 - y))
          for x, y in ((2, 9), (5, 2), (1, 6), (3, 11))),
        effect((CHEST_OPEN, 8, 21)),
    ]
    return {"chest": shut, "treasure": gold}


def coin_flight(path):
    """Монетка вылетает по path и остаётся лежать ещё три кадра."""
    return [effect((COIN, x, y)) for x, y in path] + [
        effect((COIN, *COIN_AT)), effect((COIN, *COIN_AT), (STAR, 28, 19)), effect((COIN, *COIN_AT)),
    ]


CLOD = ["nN", "nn"]
DROP = ["t"]
BUTTERFLY_PATH = [  # левый верхний угол бабочки на каждом кадре
    (27, 4), (26, 1), (24, 3), (25, 0), (26, 2),
    (27, 3), (26, 1), (27, 0), (26, 3), (27, 4), (26, 2), (27, 1), (27, 0), (27, 2),
    (26, 4), (27, 2), (26, 1), (27, 3), (26, 4), (27, 2), (27, 0), (27, 1),
    (23, 5), (18, 11), (14, 16), (14, 16), (14, 16), (14, 16), (19, 8), (25, 1),
]


def build_effects():
    """Полоски поверх вещей, чтобы шапка не закрывала. Общие для всех форм."""
    around = [(4, 7), (8, 10), (15, 11), (22, 10), (26, 7), (22, 4), (15, 3), (8, 4)]
    return {
        "hang_dizzy": [
            effect((STAR, *start), (STAR, *end))
            for _ in range(5)
            for start, end in (((1, 4), (28, 10)), ((3, 10), (26, 3)))
        ],
        "dizzy": [
            effect(*((STAR, *around[(step + shift) % 8]) for shift in (0, 3, 6)))
            for step in range(8)
        ],
        "petted": [
            effect((HEART, 2, 7), (HEART_SMALL, 24, 3)),
            effect((HEART, 1, 5), (HEART_SMALL, 25, 1)),
            effect((HEART, 2, 3), (HEART, 24, 8)),
            effect((HEART_SMALL, 3, 1), (HEART, 25, 6)),
            effect((HEART_SMALL, 2, 10), (HEART, 24, 4)),
            effect((HEART, 1, 8), (HEART_SMALL, 25, 4)),
        ],
        "grumble": [
            effect(), effect((GRUMBLE, 28, 11)), effect((GRUMBLE, 28, 10)),
            effect((GRUMBLE, 28, 11)), effect((GRUMBLE, 28, 10)), effect(), effect(), effect(),
        ],
        "dig": [effect()] * 3 + [
            effect(*((CLOD, x, y) for x, y in clods))
            for _ in range(4)
            for clods in (((12, 17), (2, 8)), ((9, 11), (4, 27)), ((6, 7), (2, 29)), ((4, 6), (13, 16)))
        ] + [effect()] * 5,
        "find": [effect()] * 2 + [
            effect(*((CLOD, x, y) for x, y in clods))
            for _ in range(3)
            for clods in (((12, 17), (2, 8)), ((9, 11), (4, 27)), ((6, 7), (2, 29)), ((4, 6), (13, 16)))
        ] + [effect((WHAT, 23, 2))] * 2 + coin_flight([(21, 17), (22, 8), (23, 5), (23, 12)]),
        **daily_effects(),
        "sneeze": [effect()] * 7 + [
            effect((PUFF, 24, 26), (DROP, 28, 27)),
            effect((PUFF, 27, 27), (DROP, 24, 30), (DROP, 31, 26)),
            effect((DROP, 26, 31), (DROP, 30, 30)),
        ] + [effect()] * 6,
        "butterfly": [
            effect((BUTTERFLY[index % 2], x, y)) for index, (x, y) in enumerate(BUTTERFLY_PATH)
        ],
        "music": [
            effect((NOTE, 1, 9)), effect((NOTE, 2, 7)), effect((NOTE, 1, 5)),
            effect((NOTE, 2, 3), (NOTES, 26, 4)), effect((NOTE, 1, 1), (NOTES, 27, 3)),
            effect((NOTES, 26, 2)), effect((NOTES, 27, 1)), effect((NOTES, 26, 0)),
        ],
        **hunt_effects(),
    }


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
    # Монетка и сундук дня. Сами они нарисованы поверх, в build_effects.
    "find": ([
        standing(eyes="down"), standing(bob=1, eyes="down", tail=TAIL_SWAY),
        *(digging(step % 2, min(step // 4 + 1, 3)) for step in range(12)),
        digging(0, 3, "wide"), digging(0, 3, "wide"),
        digging(1, 3, "wide", "open"), digging(0, 3, "wide", "open"),
        standing(eyes="wide", mouth="open"), standing(eyes="wide", mouth="smile", tail=TAIL_SWAY),
        standing(eyes="happy", mouth="smile"), standing(eyes="happy", mouth="smile", tail=TAIL_SWAY),
        standing(eyes="happy", mouth="smile"),
    ], 130),
    "chest": ([
        sitting("open", "smile"), sitting("happy", "smile", drop=-1), sitting("open", "smile"),
        sitting("happy", "smile"),
    ], 350),
    "treasure": ([
        sitting("wide"), sitting("wide", "open", drop=-1), sitting("stars", "open", drop=-2),
        sitting("stars", "open", drop=-2), sitting("stars", "smile", drop=-1),
        *(sitting("happy", "smile", drop=-(step % 2)) for step in range(5)),
    ], 240),
    # Игра с курсором. Где два взгляда, сначала все кадры «прямо», потом все «вверх».
    "notice": ([
        frame for up in (0, 1) for frame in (
            standing(), alert(up, 2), alert(up, 1, TAIL_SWAY), alert(up, 1), alert(up, 1, TAIL_SWAY))
    ], 200),
    "stalk": ([stalking(step, up) for up in (0, 1) for step in range(4)], 150),
    "poise": ([poising(wiggle, up) for up in (0, 1) for wiggle in (1, -1) * 4], 120),
    "catch": ([  # взлетает, переламывается в воздухе и ныряет носом вниз
        leaping(-6, (8, 23), (15, 7), (TAIL_LOW, 0, 24), ((8, 28), (12, 28)), ((23, 20), (24, 23))),
        leaping(-5, (8, 22), (16, 6), (TAIL_LOW, 0, 23), ((5, 27), (9, 28)), ((25, 18), (25, 21))),
        leaping(0, (8, 18), (16, 8), (TAIL_SWAY, 0, 11), ((6, 25), (10, 26)), ((25, 21), (24, 24))),
        leaping(5, (7, 14), (16, 13), (TAIL_UP, 0, 6), ((6, 21), (9, 22)), ((20, 26), (24, 26))),
        leaping(8, (7, 11), (15, 16), (TAIL_UP, 1, 2), ((6, 18), (9, 19)), ((18, 27), (23, 27))),
        leaping(9, (7, 12), (15, 18), (TAIL_SWAY, 1, 3), ((6, 20), (9, 21)), ((18, 27), (23, 27))),
        leaping(7, (7, 16), (15, 18), (TAIL_UP, 0, 8), ((7, 26), (10, 27)), ((18, 27), (23, 27)), "closed"),
        leaping(6, (7, 18), (15, 18), (TAIL_SWAY, 0, 10), ((8, 27), (11, 27)), ((18, 27), (23, 27)), "closed"),
    ], 100),
    "proud": ([
        sitting(eyes, "smile", drop=drop, tail=tail)
        for look in ("open", "up") for eyes, drop, tail in (
            ("happy", 0, TAIL_DOWN), ("happy", -1, TAIL_SWAY), ("happy", 0, TAIL_DOWN),
            ("happy", -1, TAIL_SWAY), (look, 0, TAIL_DOWN), (look, 0, TAIL_SWAY),
            ("happy", 0, TAIL_DOWN), ("happy", -1, TAIL_SWAY))
    ], 250),
    "flop": ([
        flopped("closed"), flopped("closed"), flopped("closed"), flopped("closed", lift=1),
        flopped("open", lift=2), sitting("wide"), sitting("wide", tail=TAIL_SWAY), sitting("wide"),
        sitting("wide", tail=TAIL_SWAY), sitting("wide"), sitting("wide", tail=TAIL_SWAY),
        sitting("closed", drop=1),
    ], 200),
    "watch": ([
        frame for look in ("wide", "up") for frame in (
            sitting(look), sitting(look, tail=TAIL_SWAY), sitting(look),
            sitting(look, tail=TAIL_SWAY), sitting("closed", drop=1), sitting("down", drop=1))
    ], 300),
    "lounge": ([
        frame for look in ("open", "up") for frame in (
            lounging(look), lounging(look), lounging("closed"), lounging(look),
            lounging("happy", drop=1), lounging("happy", drop=1), lounging("happy"))
    ], 400),
    "hike": ([
        standing((-2, 2, -2, 2), mouth="smile", pack=True), standing(bob=-1, mouth="smile", pack=True),
        standing((2, -2, 2, -2), tail=TAIL_SWAY, mouth="smile", pack=True),
        standing(bob=-1, tail=TAIL_SWAY, mouth="smile", pack=True),
    ], 130),
    "stretch": ([
        standing(), stretching(2, "open"), stretching(4), stretching(4, mouth="half"),
        stretching(4, mouth="open"), stretching(4, mouth="half"), stretching(2), standing(),
    ], 350),
    "sad": ([sad(None), sad(0), sad(2), sad(4)], 600),
    "hang": (hang_poses((0, "open"), (1, "open")), 170),
    "hang_dizzy": (hang_poses((0, "stars", "half"), (1, "stars", "half")), 170),
    "fly": ([flying(0), flying(1)], 90),
    "dizzy": ([dizzy(sway) for sway in (0, 1, 1, 1, 0, -1, -1, -1)], 130),
    "shake": ([
        shaking(0, [(4, 29), (26, 29)], bob=2), shaking(0, [(1, 27), (29, 27)], bob=1),
        shaking(1, [(2, 13), (12, 5)]), shaking(-1, [(0, 10), (13, 2)]),
        shaking(1, [(5, 9)]), shaking(-1, [(3, 5)]), shaking(1), shaking(0, eyes="open", mouth="smile"),
    ], 110),
    "petted": ([petted(squash) for squash in (0, 0, 1, 1, 1, 0)], 220),
    "grumble": ([
        grumbling(1, "closed"), grumbling(3, "grumpy"), grumbling(3, "grumpy", "half"),
        grumbling(3, "grumpy"), grumbling(3, "grumpy", "half"), grumbling(3, "closed"),
        grumbling(1, "closed"), grumbling(0, "closed"),
    ], 260),
    # Длительность занятий от скуки — в PetConfig, она равна числу кадров на их время.
    "tail": ([
        standing(), standing(tail=TAIL_SWAY), chasing(0, mouth="shut"), chasing(1, mouth="shut"),
        *(chasing(step % 2, reach=step % 2) for step in range(16)),
        chasing(0, 1, "smile"), chasing(1, 1, "smile"),
        standing(eyes="closed"), standing(eyes="happy", mouth="smile"),
        standing(eyes="happy", mouth="smile", tail=TAIL_SWAY), standing(eyes="happy", mouth="smile"),
    ], 110),
    "dig": ([
        standing(), digging(0, 0), digging(1, 0),
        *(digging(step % 2, 1 + (step > 4) + (step > 9)) for step in range(16)),
        digging(0, 3, "open"), digging(0, 3, "happy", "smile"), digging(0, 2, "happy", "smile"),
        digging(0, 1, "happy", "smile"), standing(eyes="happy", mouth="smile"),
    ], 140),
    "sneeze": ([
        standing(), standing(eyes="closed"), sneezing(0, 0, "down"),
        sneezing(-1, 0, "closed", "half"), sneezing(-1, -1, "closed", "half"),
        sneezing(-2, -1, "closed", "open"), sneezing(-2, -1, "closed", "open"),
        sneezing(1, 3, "closed", "open"), sneezing(1, 4, "closed", "half"), sneezing(1, 3, "closed"),
        sneezing(0, 1, "closed"), sneezing(1, 1, "closed"), sneezing(-1, 1, "closed"),
        sneezing(0, 0, "open"), standing(eyes="closed"), standing(),
    ], 140),
    "butterfly": ([
        standing(), standing(tail=TAIL_SWAY), standing(eyes="closed"),
        standing(bob=1, mouth="smile"), standing(bob=2, tail=TAIL_SWAY, mouth="smile"),
        *(running(step) for step in range(6)), pouncing(3), pouncing(5), pouncing(3),
        *(running(step) for step in range(5)), pouncing(3), pouncing(5), pouncing(3),
        sitting("open"), sitting("open"),
        *(sitting(eyes, "smile", tail=tail) for eyes, tail in (
            ("open", TAIL_DOWN), ("happy", TAIL_DOWN), ("happy", TAIL_DOWN), ("happy", TAIL_DOWN))),
        sitting("open", "half"), sitting("open"),
    ], 140),
    "music": ([
        nodding(0), nodding(2), nodding(0, tail=TAIL_SWAY), nodding(2, tail=TAIL_SWAY),
        nodding(0, "closed"), nodding(2, "closed"), nodding(0, tail=TAIL_SWAY), nodding(2),
    ], 240),
    }


# Кадры, которые программа показывает зеркально: так он кружится, а вещи остаются на месте.
TURNED = {
    "tail": [index for index in range(2, 22) if index % 8 in (2, 3, 4, 5)],
    "flop": [7, 8],  # оглядывается
}
POSES = {  # сколько поз (наклонов или взглядов) лежит в полоске друг за другом
    "hang": 5, "hang_dizzy": 5, "notice": 2, "stalk": 2, "poise": 2, "proud": 2, "watch": 2,
    "lounge": 2,
}


def wanted(redraw, name):
    """redraw — None (только недостающие), [] (перерисовать всё) или имена состояний."""
    return redraw is not None and (not redraw or name.removesuffix("_over") in redraw)


def old_states(path, redraw):
    """Описания готовых рисунков: их мог поправить человек."""
    if not path.exists():
        return {}
    states = json.loads(path.read_text(encoding="utf-8"))["states"]
    return {name: info for name, info in states.items() if not wanted(redraw, name)}


def save_strip(path, frames, redraw):
    if path.exists() and not wanted(redraw, path.stem):
        return  # рисунок мог поправить человек
    strip = QImage(SIZE * len(frames), SIZE, QImage.Format.Format_ARGB32)
    strip.fill(0)
    for index, frame in enumerate(frames):
        for y in range(SIZE):
            for x in range(SIZE):
                strip.setPixelColor(index * SIZE + x, y, frame.image.pixelColor(x, y))
    strip.save(str(path))


def save_strips(folder, redraw):
    """Сохраняет анимации текущего вида и возвращает их описание."""
    folder.mkdir(parents=True, exist_ok=True)
    meta = {}
    for name, (frames, frame_ms) in build_states().items():
        save_strip(folder / f"{name}.png", frames, redraw)
        meta[name] = {
            "file": f"{name}.png", "frame_ms": frame_ms, "heads": [frame.head for frame in frames],
        }
        if name in POSES:
            meta[name]["poses"] = POSES[name]
        if name in TURNED:
            meta[name]["turned"] = TURNED[name]
    return meta


def main(redraw=None):
    states = save_strips(OUT, redraw)
    for name, frames in build_effects().items():
        save_strip(OUT / f"{name}_over.png", frames, redraw)
        states[name]["over"] = f"{name}_over.png"
    for skill, (light, dark) in ACCENTS.items():
        for Style.stage in (2, 3):
            Style.colors = {**PALETTE, "a": light, "e": dark}
            if Style.stage == 3:
                Style.colors["b"] = dark
            save_strips(OUT / f"{skill}_{Style.stage}", redraw)
    path = OUT / "animations.json"
    states |= old_states(path, redraw)
    meta = {"frame_size": SIZE, "head_base": HEAD_BASE, "states": states}
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Рисует спрайты лисёнка")
    parser.add_argument("--redraw", nargs="*", metavar="состояние", help="перерисовать и готовые")
    main(parser.parse_args().redraw)

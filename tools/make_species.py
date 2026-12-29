"""Рисует котёнка и панду в assets/species/<вид>.

Кадры, папки форм и animations.json устроены так же, как у лисёнка, см. make_sprites.py.
Голова у всех 16x14 точек, и глаза на одном месте, поэтому вещи подходят каждому.

Запуск: .venv\\Scripts\\python.exe tools\\make_species.py
Готовые рисунки не трогает, дорисовывает только недостающие. Ключ --redraw перерисовывает все,
а --redraw catch stalk — только эти состояния.
"""

import argparse
import json
import sys
from pathlib import Path

from PySide6.QtGui import QImage, QPainter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools import make_sprites as fox
from tools.make_sprites import (
    ACCENTS, BOOK, BUTTERFLY, HEAD_BASE, PACK, PALETTE, SIZE, Frame, Style, effect, mirrored,
    old_states, wanted,
)

OUT = ROOT / "assets" / "species"
MARK = [".aa.", "aeea", ".aa."]  # знак на лбу, как у лисёнка


def line(points):
    """Все точки ломаной, соседние касаются друг друга."""
    found = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        found += [
            (round(x0 + (x1 - x0) * i / steps), round(y0 + (y1 - y0) * i / steps))
            for i in range(steps + 1)
        ]
    return list(dict.fromkeys(found))


def rope(frame, points, dx=0, dy=0, tip=4):
    """Тонкий полосатый хвост толщиной в две точки, с контуром. Последние точки — кончик."""
    path = [(x + dx, y + dy) for x, y in line(points)]
    colors = {}
    for index, (x, y) in enumerate(path):
        color = "a" if index >= len(path) - tip else "q" if index % 5 in (3, 4) else "o"
        for spot in ((x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)):
            colors[spot] = color
    for x, y in colors:
        for spot in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if spot not in colors:
                frame.dot(*spot, "k")
    for (x, y), color in colors.items():
        frame.dot(x, y, color)


def columns(frame, rows, x, y, shift):
    """Рисует столбцами: shift(номер столбца) — на сколько он ниже."""
    for column in range(len(rows[0])):
        frame.put([row[column] for row in rows], x + column, y + shift(column))


def chest_states(sit):
    """Сидит с сундуком дня и радуется, когда его открыли."""
    return {
        "chest": ([
            sit("open", "smile"), sit("happy", "smile", drop=-1), sit("open", "smile"),
            sit("happy", "smile"),
        ], 350),
        "treasure": ([
            sit("wide"), sit("wide", "open", drop=-1), sit("stars", "open", drop=-2),
            sit("stars", "open", drop=-2), sit("stars", "smile", drop=-1),
            *(sit("happy", "smile", drop=-(step % 2)) for step in range(5)),
        ], 240),
    }


class Cat:
    """Серый полосатый котёнок: острые уши, усы, длинный тонкий хвост."""

    name = "cat"
    colors = PALETTE | {
        "o": "#8d96ad", "d": "#6d758e", "l": "#aab3c7", "q": "#596079", "w": "#f6f3f4",
        "g": "#cfd0da", "e": "#f0a3ac", "b": "#f6f3f4", "a": "#f6f3f4", "G": "#8fd14f",
        "c": "#e0567a", "C": "#b53a60", "f": "#f38ba6",  # клубок
    }
    HEAD = [
        ".kk..........kk.",
        ".kok........kok.",
        ".koek......keok.",
        ".koeekkkkkkeeok.",
        ".kooooqooqooook.",
        "koooooqooqoooook",
        "kooooooooooooook",
        "kooooooooooooook",
        "kqooooooooooooqk",
        "koooooowwwwooook",
        "kqoooowwwwwwooqk",
        ".kooooowwwwoook.",
        "..kkddddddddkk..",
        "....kkkkkkkk....",
    ]
    HEAD_ALERT = [  # уши торчком: на две строки выше
        ".kk..........kk.", ".kok........kok.", ".kok........kok.", ".koek......keok.",
    ] + HEAD[2:]
    HEAD_SAD = [
        "................",
        "................",
        "................",
        "....kkkkkkkk....",
        ".kkkoooqooqokkk.",
        "koookoqooqokoook",
        "keeookoooookoeek",
        ".kkkoooooooookk.",
    ] + HEAD[8:]
    BODY = [
        "...kkkkkkkkkk..",
        ".kkoqooqooqok..",
        "kooooqooqoooook",
        "koooooooooooook",
        "kooooooooooowwk",
        "kddooooooooowwk",
        ".kddoooooowwwk.",
        "..kkkkkkkkkkk..",
    ]
    LEG = ["kok", "kok", "kbk", "kkk"]
    LEG_FAR = ["kdk", "kdk", "kbk", "kkk"]
    SIT = [
        "...kkkkkk...",
        "..kqowwoqk..",
        "..koowwook..",
        ".kqoowwooqk.",
        ".koodwwdook.",
        "kqoodwwdooqk",
        "koookbbkoook",
        ".kkkkbbkkkk.",
    ]
    CURL = [
        ".......kkkkkkkkk........",
        "....kkkoqooqooqokk......",
        "..kkoooooqooqooqookk....",
        ".kooqoooooooooooooook...",
        ".koooqooooooooooooooook.",
        "koqoooooooooooooooooook.",
        "kooqoooooooooooooooooook",
        "kdooooooooooooooooooodk.",
        ".kddooooooooooooooodkk..",
        "..kkkkkkkkkkkkkkkkkk....",
    ]
    HANG_BODY = [
        ".kqowwwwoqk.",
        ".koowwwwook.",
        ".kqowwwwoqk.",
        ".koowwwwook.",
        ".kqowwwwoqk.",
        ".koowwwwook.",
        ".kdoowwoodk.",
        "..kkkkkkkk..",
    ]
    HANG_LEG = ["kook", "kook", "kqqk", "kook", "kbbk", ".kk."]
    HANG_PAW = ["kook", "kook", "kbbk", ".kk."]
    FLY_BODY = [
        "..kkkkkkkkkkkk..",
        "..kqoowwwwooqk..",
        ".koooowwwwooook.",
        ".kqooowwwwoooqk.",
        ".koooowwwwooook.",
        "..kdooowwooodk..",
        "...kkkkkkkkkk...",
    ]
    YARN = (
        [".kkk.", "kfcck", "kcfCk", "kCcfk", ".kkk."],
        [".kkk.", "kcfck", "kfcck", "kcCfk", ".kkk."],
    )

    # --- части ----------------------------------------------------------

    def tails(self, frame, sway=0, dx=0, dy=0):
        """Хвост трубой, кончик загнут: sway — в какую сторону."""
        second = [[(8, 23), (4, 21), (2, 17), (4, 13)], [(8, 23), (4, 21), (3, 17), (1, 14)]]
        first = [[(9, 22), (7, 18), (7, 12), (4, 9)], [(9, 22), (6, 18), (7, 12), (10, 9)],
                 [(9, 22), (7, 19), (6, 15), (6, 9)]]
        if Style.stage == 3:
            rope(frame, second[sway % 2], dx, dy)
        rope(frame, first[sway], dx, dy)

    def sitting_tail(self, frame, sway=0):
        if Style.stage == 3:
            rope(frame, [(11, 28), (6, 27), (4, 22), (6 - 2 * sway, 18)])
        rope(frame, [(11, 29), (4, 29), (2, 26), (3 + sway, 23)])

    def head(self, frame, x, y, eyes="open", mouth="shut", sad=False, alert=False):
        frame.head = (x, y)
        frame.put(self.HEAD_SAD if sad else self.HEAD, x, y)
        if alert:
            frame.put(self.HEAD_ALERT, x, y - 2)
        for side in (x - 2, x + 16):  # усы
            frame.put(["kk"], side, y + 9)
            frame.put(["kk"], side, y + 11)
        if Style.stage == 3:
            frame.put(MARK, x + 6, y + 4)
        left, right = x + 4, x + 11
        looks = {
            "open": (["Gk", "Gk", "kk"], 0, 6), "wide": (["kkk", "kGk", "kkk"], -1, 6),
            "up": (["kGk", "kGk", "kkk", "kkk"], -1, 4),
            "down": (["kk", "Gk"], 0, 8), "closed": (["kkk"], -1, 8),
            "happy": ([".k.", "k.k"], -1, 7), "stars": (["kykk", "yyyk", "kykk"], -1, 6),
            "grumpy": (["kk.", ".kk", ".Gk"], -1, 6),
        }
        rows, dx, dy = looks[eyes]
        frame.put(rows, left + dx, y + dy)
        frame.put(mirrored(rows) if eyes == "grumpy" else rows, right + dx, y + dy)
        frame.put(["pp"], x + 8, y + 9)
        shapes = {
            "shut": ([".kk.", "k..k"], 10), "smile": (["k..k", ".kk."], 10),
            "half": (["kppk", ".kk."], 10), "open": (["kkkk", "kppk", "kppk", ".kk."], 10),
        }
        rows, dy = shapes[mouth]
        frame.put(rows, x + 7, y + dy)

    def legs(self, frame, moves=(0, 0, 0, 0), base=0, dx=0):
        for x, near, far in ((9, moves[0], moves[1]), (18, moves[2], moves[3])):
            frame.put(self.LEG_FAR, x + 2 + far + dx, 28 + base)
            frame.put(self.LEG, x + near + dx, 28 + base)

    # --- позы -----------------------------------------------------------

    def stand(self, moves=(0, 0, 0, 0), bob=0, sway=0, eyes="open", mouth="shut", lift=0,
              nod=(0, 0), dx=0, alert=False, pack=False):
        frame = Frame()
        self.tails(frame, sway, dx, bob - lift)
        self.legs(frame, moves, -lift, dx)
        frame.put(self.BODY, 8 + dx, 21 + bob - lift)
        if pack:
            frame.put(PACK, 8 + dx, 14 + bob - lift)
        self.head(frame, 15 + nod[0] + dx, 9 + nod[1] + bob - lift, eyes, mouth, alert=alert)
        return frame

    def run(self, step):
        return (
            self.stand((-2, 1, 2, -2), sway=2), self.stand((-1, 0, 1, 0), bob=-1),
            self.stand((2, -2, -2, 1), sway=1), self.stand((1, 0, -1, 1), bob=-1, sway=2),
        )[step % 4]

    def sit(self, eyes="open", mouth="shut", drop=0, sway=0, sad=False, side=0):
        frame = Frame()
        self.sitting_tail(frame, sway)
        frame.put(self.SIT, 10, 24)
        self.head(frame, 8 + side, 11 + drop, eyes, mouth, sad)
        return frame

    def study(self, page, eyes, paw=False, sway=0):
        frame = self.sit(eyes, sway=sway)
        frame.put(BOOK[page], 11, 26)
        if paw:  # листает лапой
            frame.put(["kkkk", "kook", "kbbk", "kkkk"], 18, 24)
        return frame

    def sleep(self, breath, zs=(), lift=0, eyes="closed", mouth="shut"):
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(5, 26), (3, 22), (5, 18), (8, 17)])
        frame.put(self.CURL, 3, 22 - breath)
        if breath:
            frame.put([self.CURL[-2], self.CURL[-1]], 3, 30)
        self.head(frame, 13, 17 - lift, eyes, mouth)
        rope(frame, [(4, 27), (8, 30), (19, 30)])
        for x, y in zs:
            frame.put(["zzzz", "..z.", ".z..", "zzzz"], x, y)
        return frame

    def pounce(self, lift, mouth="smile"):
        frame = self.stand((-1, -1, -1, -1), sway=2, eyes="wide", mouth=mouth, lift=lift)
        for y in (23, 25):
            frame.put(["kkkkkkkk", "okbbbbbk", "kkkkkkkk"], 24, y - lift)
        return frame

    def crouch(self, wiggle):
        """Припал к земле и виляет задом перед прыжком."""
        frame = Frame()
        self.tails(frame, 1 + wiggle, -wiggle, 4)
        self.legs(frame, (-1, 0, 1, 1))
        frame.put(self.BODY, 8 - wiggle, 23)
        self.head(frame, 15, 15, "wide")
        return frame

    def creep(self, step, up):
        """Стелется по земле, лопатки ходят, кончик хвоста дёргается."""
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(9, 24), (5, 23), (2, 20 + step % 2)])
        rope(frame, [(9, 26), (4, 27), (1, 27 - 3 * (step % 2))])
        move = (-3, 0, 3, 0)[step]
        self.legs(frame, (move, -move, -move, move))
        columns(frame, self.BODY, 8, 23, lambda c: -(1 if (c < 7) == (step < 2) else 0))
        self.head(frame, 15, 16 - 2 * up, "up" if up else "wide")
        return frame

    def poise(self, wiggle, up):
        """Зад вверх и из стороны в сторону, грудь на земле."""
        frame = Frame()
        self.tails(frame, 1 + (wiggle > 0), wiggle, -1)
        frame.put(self.LEG_FAR, 11, 28)
        frame.put(self.LEG, 9, 28)
        columns(frame, self.BODY, 8 + wiggle, 20, lambda c: c * 5 // 15)
        for dy in (-1, 0):
            frame.put(["kkkkkkk", "ooobbbk", "kkkkkkk"], 23 - dy, 29 + dy)
        self.head(frame, 15, 16 - 2 * up, "up" if up else "wide")
        return frame

    def spring(self, slope, y, head, reach, hind):
        """Длинный низкий прыжок: вытянулся в струнку, лапы вперёд."""
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(9, y + 3), (5, y + 1), (2, y + 3)])
        rope(frame, [(9, y + 4), (5, y + 6), (1, y + 4 + slope)])
        for x, foot in hind:
            frame.put(self.LEG, x, foot)
        columns(frame, self.BODY, 8, y, lambda c: c * slope // 15)
        for dy in (0, 3):
            frame.put(["kkkkkkkk", "ooobbbbk", "kkkkkkkk"], 24, reach + dy)
        self.head(frame, *head, "wide", "open")
        return frame

    def flop(self, eyes, lift=0, mouth="half"):
        frame = Frame()
        self.tails(frame, 2, -2, 3)
        for x, paw in ((3, "kbbook"), (25, "koobbk")):
            frame.put(["kkkkkk", paw, "kkkkkk"], x, 29)
        frame.put(self.BODY, 7, 24)
        self.head(frame, 13, 18 - lift, eyes, mouth)
        return frame

    def stretch_low(self, depth, eyes="closed", mouth="shut"):
        """Зад вверху, передние лапы далеко вперёд."""
        frame = Frame()
        self.tails(frame, 2, 0, -1)
        frame.put(self.LEG_FAR, 11, 28)
        frame.put(self.LEG, 9, 28)
        columns(frame, self.BODY, 8, 20, lambda column: column * depth // 15)
        for dy in (-1, 0):
            frame.put(["kkkkkkkkkkkk", "ooookbbbbbbk", "kkkkkkkkkkkk"], 19 - dy, 29 + dy)
        self.head(frame, 15, 11 + depth, eyes, mouth)
        return frame

    def arch(self, height, eyes="closed"):
        """Выгнул спину дугой."""
        frame = Frame()
        self.tails(frame, 2, 0, -1)
        self.legs(frame, (2, 1, -1, -1))
        for x in (11, 13, 17, 19):  # на прямых лапах
            frame.put(["kok"] * 5, x, 23)
        columns(frame, self.BODY, 8, 21, lambda c: -round(height * (1 - ((c - 7) / 7) ** 2)))
        self.head(frame, 15, 12, eyes)
        return frame

    def hang(self, pose, kick, eyes, mouth):
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(19, 25), (23, 27), (25 + kick, 23)])
        rope(frame, [(13, 25), (8, 27), (6, 24), (4 - kick, 20)])
        for x, up in ((11, kick), (17, 1 - kick)):
            frame.put(self.HANG_LEG, x, 26 - up * 2)
        frame.put(self.HANG_BODY, 10, 18)
        for x, up in ((9, 1 - kick), (19, kick)):
            frame.put(self.HANG_PAW, x, 19 - up)
        frame.lean(pose * 0.17, 17)
        self.head(frame, 8, 4, eyes, mouth)
        return frame

    def fly(self, flap):
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(20, 22), (27, 12), (25 + 3 * flap, 4)])
        rope(frame, [(11, 22), (4, 13), (6 - 3 * flap, 4)])
        for rows, y in ((fox.FLY_ARM, 16 - flap), (fox.FLY_LEG, 24)):
            frame.put(rows, 1, y)
            frame.put(mirrored(rows), 31 - len(rows[0]), y)
        frame.put(self.FLY_BODY, 8, 20)
        self.head(frame, 8, 7 + flap, "wide", "open")
        return frame

    def shake(self, side, dust=(), bob=0, eyes="closed", mouth="shut"):
        frame = Frame()
        self.tails(frame, 0 if side > 0 else 1, 0, bob)
        self.legs(frame)
        frame.put(self.BODY, 8 + side, 21 + bob)
        self.head(frame, 15 + side, 9 + bob, eyes, mouth)
        for x, y in dust:
            frame.put(["uu", "uu"], x, y)
        return frame

    def spin(self, step, reach=0, mouth="open", eyes="wide"):
        """Кружится: хвост маячит перед носом."""
        frame = Frame()
        if Style.stage == 3:
            rope(frame, [(22, 23), (27, 20), (29, 14 + 2 * step)])
        self.legs(frame, (1 - 2 * step, 2 * step, 2 * step - 1, -2 * step))
        frame.put(mirrored(self.BODY), 9, 21 - step)
        rope(frame, [(22, 22), (26, 19), (26 + step, 13), (23, 9 + 2 * step)])
        self.head(frame, 5 + reach, 11 + step, eyes, mouth)
        for x, y in ((1, 29), (4, 27)) if step else ((29, 29), (27, 27)):
            frame.put(["uu", "uu"], x, y)
        return frame

    def play(self, ball, paw, turn=0, eyes="wide", mouth="shut", sway=0, drop=0):
        """Катает клубок лапой. ball — (x, y) клубка, paw — 0 на земле, 1 замах, 2 удар."""
        frame = Frame()
        self.tails(frame, sway, -4, 2)
        self.legs(frame, (0, 0, -1, -1), dx=-4)
        frame.put(self.BODY, 4, 22)
        if ball:
            frame.put(self.YARN[turn % 2], *ball)
        if paw == 1:
            frame.put(["kkkk", "obbk", "kkkk"], 24, 20)
        self.head(frame, 10, 11 + drop, eyes, mouth)
        if paw == 2:
            frame.put(["kkkkkkk", "ooookbk", "kkkkkkk"], 18, 26)
        return frame

    # --- состояния ------------------------------------------------------

    def states(self):
        stand, sit, spin, run = self.stand, self.sit, self.spin, self.run
        cheer = {"eyes": "happy", "mouth": "smile"}
        balls = [  # клубок отскакивает от лапы и прикатывается обратно
            ((25, 27), 1), ((25, 27), 2), ((26, 24), 2), ((27, 20), 0), ((27, 24), 0), ((26, 27), 0),
        ]
        return {
            "stand": ([
                stand(), stand(sway=2), stand(sway=1), stand(sway=2, eyes="closed"), stand(),
                stand(sway=2),
            ], 320),
            "walk": ([run(step) for step in range(4)], 100),
            "sleep": ([
                self.sleep(0), self.sleep(0, [(24, 12)]), self.sleep(1, [(24, 11), (28, 6)]),
                self.sleep(1, [(27, 6)]),
            ], 800),
            "study": ([
                self.study(0, "down"), self.study(0, "down", sway=1), self.study(0, "closed"),
                self.study(0, "down", paw=True, sway=1), self.study(1, "down", paw=True),
                self.study(0, "down"),
            ], 600),
            "yawn": ([
                sit(), sit("closed", "half"), sit("closed", "open", drop=-1),
                sit("closed", "open", drop=-1), sit("closed", "half"), sit("closed"),
            ], 280),
            "happy": ([
                stand(**cheer), stand(sway=2, lift=3, **cheer), stand(sway=1, lift=5, **cheer),
                stand(sway=2, lift=3, **cheer),
            ], 130),
            "notice": ([
                frame for up in (0, 1) for frame in (
                    stand(), *(stand(eyes="up" if up else "wide", nod=(-up, nod), sway=sway, alert=True)
                               for nod, sway in ((-2, 2), (-1, 1), (-1, 2), (-1, 1))))
            ], 160),
            "stalk": ([self.creep(step, up) for up in (0, 1) for step in range(4)], 110),
            "poise": ([self.poise(wiggle, up) for up in (0, 1) for wiggle in (1, -1) * 5], 80),
            "catch": ([
                self.spring(-6, 23, (14, 8), 20, ((8, 28), (11, 28))),
                self.spring(-3, 20, (14, 9), 20, ((4, 27), (7, 28))),
                self.spring(0, 19, (14, 11), 22, ((3, 24), (6, 25))),
                self.spring(2, 19, (14, 13), 24, ((3, 24), (6, 25))),
                self.spring(4, 19, (14, 15), 26, ((5, 26), (8, 27))),
                self.spring(5, 20, (14, 17), 28, ((8, 28), (11, 28))),
            ], 95),
            "proud": ([
                sit(eyes, "smile", drop=drop, sway=sway)
                for look in ("open", "up") for eyes, drop, sway in (
                    ("happy", -1, 0), ("happy", 0, 1), ("happy", -1, 0), (look, 0, 1), (look, 0, 0),
                    ("closed", -1, 1), ("happy", 0, 0), ("happy", -1, 1))
            ], 220),
            "flop": ([
                self.flop("closed"), self.flop("closed"), self.flop("stars"), self.flop("stars", 1),
                self.flop("wide", 2), sit("wide"), sit("wide", sway=1), sit("wide"),
                sit("wide", sway=1), sit("grumpy"), sit("grumpy", sway=1), sit("closed"),
            ], 180),
            "watch": ([
                frame for look in ("wide", "up") for frame in (
                    sit(look), sit(look, sway=1), sit(look), sit(look, sway=1),
                    sit("grumpy", drop=1), sit("closed", drop=1, sway=1))
            ], 270),
            "lounge": ([
                self.sleep(0, lift=lift, eyes=eyes, mouth="smile")
                for look in ("open", "up") for lift, eyes in (
                    (4, look), (4, look), (4, "closed"), (4, look), (3, "happy"), (3, "happy"),
                    (4, "happy"))
            ], 380),
            "hike": ([
                stand((-2, 1, 2, -2), sway=2, mouth="smile", pack=True),
                stand((-1, 0, 1, 0), bob=-1, mouth="smile", pack=True),
                stand((2, -2, -2, 1), sway=1, mouth="smile", pack=True),
                stand((1, 0, -1, 1), bob=-1, sway=2, mouth="smile", pack=True),
            ], 100),
            "stretch": ([
                stand(), self.stretch_low(2, "open"), self.stretch_low(4),
                self.stretch_low(4, mouth="open"), self.stretch_low(3), self.arch(3), self.arch(4),
                stand(sway=2, eyes="happy"),
            ], 350),
            "sad": ([
                sit("down", drop=2, sad=True), sit("down", drop=2, sad=True, sway=1),
                sit("closed", drop=2, sad=True, sway=1), sit("down", drop=2, sad=True),
            ], 600),
            "hang": (self.hangs("open", "shut"), 170),
            "hang_dizzy": (self.hangs("stars", "half"), 170),
            "fly": ([self.fly(0), self.fly(1)], 90),
            "dizzy": ([
                sit("stars", "half", drop=1, side=side, sway=side > 0)
                for side in (0, 1, 1, 1, 0, -1, -1, -1)
            ], 130),
            "shake": ([
                self.shake(0, [(4, 29), (26, 29)], bob=2), self.shake(0, [(1, 27), (29, 27)], bob=1),
                self.shake(1, [(2, 6), (12, 5)]), self.shake(-1, [(0, 10), (13, 2)]),
                self.shake(1, [(14, 6)]), self.shake(-1), self.shake(1),
                self.shake(0, eyes="grumpy"),
            ], 110),
            "petted": ([
                sit("happy", "smile", drop=2 + drop, sway=sway)
                for drop, sway in ((0, 0), (0, 1), (1, 1), (1, 0), (1, 0), (0, 1))
            ], 220),
            "grumble": ([
                self.sleep(0, lift=lift, eyes=eyes, mouth=mouth) for lift, eyes, mouth in (
                    (1, "closed", "shut"), (4, "grumpy", "shut"), (4, "grumpy", "open"),
                    (4, "grumpy", "shut"), (4, "grumpy", "half"), (3, "closed", "shut"),
                    (1, "closed", "shut"), (0, "closed", "shut"))
            ], 260),
            "tail": ([
                stand(), stand(sway=2, eyes="wide"), spin(0, mouth="shut"), spin(1, mouth="shut"),
                *(spin(step % 2, reach=2 * (step % 2)) for step in range(24)),
                spin(0, 1, "smile", "happy"), spin(1, 1, "smile", "happy"),
                sit("stars", "half", side=1), sit("stars", "half", side=-1),
                sit("closed"), sit("happy", "smile", sway=1), sit("happy", "smile"), stand(),
            ], 90),
            "dig": ([
                self.play((25, 27), 0), self.play((25, 27), 0, sway=1),
                *(self.play(ball, paw, turn=step + turn, sway=step % 3)
                  for turn in range(4) for step, (ball, paw) in enumerate(balls)),
                self.play((25, 27), 2, eyes="happy", mouth="smile"),
                self.play((25, 27), 2, 1, "happy", "smile", 1),
                self.play((25, 27), 2, 0, "happy", "smile", 2),
                self.play((25, 27), 0, 0, "closed"),
            ], 110),
            "find": ([  # что-то блеснуло: припал, прыгнул и накрыл лапой
                stand(eyes="down"), stand(eyes="wide", sway=2),
                *(self.crouch(wiggle) for wiggle in (1, -1, 1, -1, 1)),
                self.pounce(3), self.pounce(6), self.pounce(3),
                self.play(None, 2, eyes="wide"), self.play(None, 2, eyes="down", sway=1),
                self.play(None, 1, eyes="wide"), self.play(None, 2, eyes="wide", mouth="open", sway=2),
                self.play(None, 1, eyes="wide", mouth="open"), self.play(None, 0, eyes="wide", sway=1),
                self.play(None, 0, eyes="happy", mouth="smile"),
                self.play(None, 0, eyes="happy", mouth="smile", sway=1),
                self.play(None, 0, eyes="happy", mouth="smile"),
            ], 130),
            **chest_states(sit),
            "sneeze": ([
                stand(), stand(eyes="closed", sway=2), stand(eyes="down", sway=2),
                stand(eyes="closed", mouth="half", nod=(-1, 0)),
                stand(eyes="closed", mouth="half", nod=(-1, -1)),
                stand(eyes="closed", mouth="open", nod=(-2, -1)),
                stand(eyes="closed", mouth="open", nod=(-2, -2)),
                stand(eyes="closed", mouth="open", nod=(1, 4), sway=1),
                stand(eyes="closed", mouth="half", nod=(1, 5), sway=1),
                stand(eyes="closed", nod=(1, 3), sway=1), stand(eyes="closed", nod=(0, 1)),
                stand(eyes="wide", sway=2), stand(eyes="grumpy", sway=2), stand(eyes="grumpy"),
                stand(eyes="closed"), stand(),
            ], 130),
            "butterfly": ([
                stand(eyes="wide"), stand(eyes="wide", sway=2), self.crouch(0), self.crouch(1),
                self.crouch(0), self.crouch(1),
                *(run(step) for step in range(6)), self.pounce(3), self.pounce(5), self.pounce(4),
                *(run(step) for step in range(6)), self.pounce(2), self.pounce(5), self.pounce(4),
                self.crouch(0), sit("wide"), sit("wide", sway=1), sit("wide", "smile"),
                sit("happy", "smile", sway=1), sit("happy", "smile"), sit("wide", "half", sway=1),
                sit("grumpy"),
            ], 120),
            "music": ([
                self.stand(nod=(0, nod), sway=sway, eyes=eyes, mouth="smile")
                for nod, sway, eyes in (
                    (0, 2, "happy"), (2, 1, "happy"), (0, 2, "happy"), (2, 1, "happy"),
                    (0, 2, "closed"), (2, 1, "closed"), (0, 2, "happy"), (2, 1, "happy"))
            ], 220),
        }

    def hangs(self, eyes, mouth):
        return [self.hang(pose, kick, eyes, mouth) for pose in range(-2, 3) for kick in (0, 1)]

    def effects(self):
        shared = fox.build_effects()
        path = [
            (26, 3), (27, 2), (26, 4), (25, 3), (26, 2), (27, 3),
            (26, 1), (27, 0), (26, 2), (27, 3), (26, 1), (27, 0), (27, 1), (27, 0), (26, 3),
            (27, 4), (26, 2), (27, 1), (26, 0), (27, 2), (26, 4), (27, 1), (27, 0), (24, 2),
            (20, 6), (14, 16), (14, 16), (14, 16), (14, 16), (14, 16), (19, 8), (26, 1),
        ]
        names = (
            "hang_dizzy", "dizzy", "petted", "grumble", "sneeze", "music", *fox.hunt_effects(),
            *fox.daily_effects(),
        )
        return {name: shared[name] for name in names} | {
            "find": [effect(), effect((fox.STAR, 28, 26))] + [effect((fox.STAR, 27, 27)), effect()] * 2
            + [effect((fox.STAR, 27, 27))] + [effect()] * 5
            + fox.coin_flight([(24, 20), (22, 9), (23, 4), (23, 13)]),
            "butterfly": [effect((BUTTERFLY[i % 2], x, y)) for i, (x, y) in enumerate(path)],
        }

    turned = {
        "tail": [index for index in range(2, 30) if index % 6 in (2, 3, 4)],
        "flop": fox.TURNED["flop"],
    }
    rolled = {}


class Panda:
    """Круглая панда: чёрные уши, лапы и пятна у глаз. Взрослой за спиной растёт бамбук."""

    name = "panda"
    colors = PALETTE | {
        "w": "#fbf8f1", "g": "#d8d3cc", "B": "#47414f", "D": "#332d3a", "b": "#47414f",
        "e": "#6d6577", "a": "#fbf8f1", "o": "#47414f", "d": "#332d3a",
        "j": "#7cb342", "J": "#4f7f2a", "L": "#9ccc65",  # бамбук
    }
    HEAD = [
        ".kkk........kkk.",
        "kBBBk......kBBBk",
        "kBeeBkkkkkkBeeBk",
        "kBeBwwwwwwwwBeBk",
        ".kBwwwwwwwwwwBk.",
        ".kwwwwwwwwwwwwk.",
        "kwwwwwwwwwwwwwwk",
        "kwwwwwwwwwwwwwwk",
        "kwwwwwwwwwwwwwwk",
        "kwwwwwwwwwwwwwwk",
        "kwwwwwwwwwwwwwwk",
        ".kgwwwwwwwwwwgk.",
        "..kkggggggggkk..",
        "....kkkkkkkk....",
    ]
    HEAD_SAD = [
        "................",
        "................",
        "................",
        "...kkkkkkkkkk...",
        ".kkwwwwwwwwwwkk.",
        "kBBkwwwwwwwwkBBk",
        "kBeBkwwwwwwkBeBk",
        "kBBkwwwwwwwwkBBk",
        "kkkwwwwwwwwwwkkk",
    ] + HEAD[9:]
    HEAD_ALERT = [".kkk........kkk.", "kBBBk......kBBBk", "kBeBk......kBeBk"] + HEAD[1:]
    PATCH = [".BBB.", "BBBBB", "BBBBB", "BBBB."]
    BODY = [
        "....kkkkkkkk...",
        "..kkwwwwwBBBk..",
        ".kwwwwwwBBBBBk.",
        "kwwwwwwwBBBBBBk",
        "kwwwwwwwBBBBBBk",
        "kwwwwwwwBBBBBBk",
        "kgwwwwwwwBBBBBk",
        ".kggwwwwwgBBBk.",
        "..kkkkkkkkkkk..",
    ]
    LEG = ["kBBBk", "kBBBk", "kbbbk", "kkkkk"]
    LEG_FAR = ["kDDDk", "kDDDk", "kbbbk", "kkkkk"]
    SIT = [
        "..kkkkkkkkkkkk..",
        ".kBBBBBBBBBBBBk.",
        "kBBBBwwwwwwBBBBk",
        "kBBkwwwwwwwwkBBk",
        "kbbkwwwwwwwwkbbk",
        "kkkwwwwwwwwwwkkk",
        "kBBBkwwwwwwkBBBk",
        "kbbBBkggggkBBbbk",
        ".kkkkkkkkkkkkkk.",
    ]
    LIE = [  # спит на животе
        "......kkkkkkkkkkk.......",
        "...kkkwwwwwwwwBBBkk.....",
        "..kwwwwwwwwwwBBBBBBkk...",
        ".kwwwwwwwwwwwBBBBBBBBk..",
        "kwwwwwwwwwwwwBBBBBBBBBk.",
        "kwwwwwwwwwwwwBBBBBBBBBk.",
        "kBBkwwwwwwwwwBBBBBBBBBk.",
        "kBBBkgwwwwwwwBBBBBBBBBk.",
        "kbbbBkggggggggBBBBBBBk..",
        ".kkkkkkkkkkkkkkkkkkkk...",
    ]
    HANG_BODY = [
        "..kBBBBBBBBBBk..",
        ".kBwwwwwwwwwwBk.",
        ".kwwwwwwwwwwwwk.",
        ".kwwwwwwwwwwwwk.",
        ".kwwwwwwwwwwwwk.",
        ".kgwwwwwwwwwwgk.",
        "..kggwwwwwwggk..",
        "...kkkkkkkkkk...",
    ]
    HANG_LEG = ["kBBBk", "kBBBk", "kBBBk", "kbbbk", ".kkk."]
    HANG_PAW = ["kBBBk", "kBBBk", "kBBBk", "kbbbk", ".kkk."]
    FLY_BODY = [
        "..kkkkkkkkkkkk..",
        ".kBBBBBBBBBBBBk.",
        "kBwwwwwwwwwwwwBk",
        "kwwwwwwwwwwwwwwk",
        "kwwwwwwwwwwwwwwk",
        "kgwwwwwwwwwwwwgk",
        ".kkggwwwwwwggkk.",
        "...kkkkkkkkkk...",
    ]
    ARM_UP = [".kkk...", "kbbbk..", "kBBBk..", "kBBBBk.", ".kBBBBk", "..kBBBB", "...kkkk"]
    TAIL = [".kk.", "kaak", "kaak", ".kk."]
    TAIL_BIG = [".kkk.", "kaaak", "kaaak", "kaaak", ".kkk."]
    SPROUT = [  # ветка за спиной: взрослая форма
        "kkk...kk",
        "kaak.kak",
        ".kaakaak",
        "..kaajk.",
        "kkkkjk..",
        "kaaaajk.",
        ".kkkkjk.",
        "....kjk.",
        ".....kjk",
        ".....kjk",
    ]

    # --- части ----------------------------------------------------------

    def sprout(self, frame, x, y):
        if Style.stage == 3:
            frame.put(self.SPROUT, x, y)

    def tail(self, frame, x, y):
        frame.put(self.TAIL_BIG if Style.stage > 1 else self.TAIL, x, y)

    def head(self, frame, x, y, eyes="open", mouth="shut", sad=False, alert=False):
        frame.head = (x, y)
        frame.put(self.HEAD_SAD if sad else self.HEAD, x, y)
        if alert:
            frame.put(self.HEAD_ALERT, x, y - 2)
        if Style.stage == 3:
            frame.put(MARK, x + 6, y + 3)
        frame.put(self.PATCH, x + 3, y + 6)
        frame.put(mirrored(self.PATCH), x + 10, y + 6)
        left, right = x + 4, x + 11
        looks = {
            "open": (["wk", "kk"], 1, 7), "wide": (["wwk", "wkk", "kkk"], 0, 6),
            "up": (["kwk", "kkk"], 0, 6), "down": (["kk", "wk"], 1, 8),
            "closed": (["ggg"], 0, 8), "half": (["ggg", ".wk"], 0, 7),
            "happy": ([".w.", "w.w"], 0, 7), "stars": ([".y.", "yyy", ".y."], 0, 6),
            "grumpy": (["kk..", "..kk", "....", ".www", "..wk"], -1, 4),
        }
        rows, dx, dy = looks[eyes]
        frame.put(rows, left + dx, y + dy)
        frame.put(mirrored(rows) if eyes == "grumpy" else rows, right + dx, y + dy)
        frame.put(["kk"], x + 8, y + 9)
        shapes = {
            "shut": (["kk"], 1, 11), "smile": (["k..k", ".kk."], 0, 10),
            "half": (["kppk", ".kk."], 0, 10), "open": (["kkkk", "kppk", "kppk", ".kk."], 0, 10),
            "chew": (["kggk", ".kk."], 0, 10),
        }
        rows, dx, dy = shapes[mouth]
        frame.put(rows, x + 7 + dx, y + dy)

    def legs(self, frame, moves=(0, 0, 0, 0), base=0):
        for x, near, far in ((8, moves[0], moves[1]), (17, moves[2], moves[3])):
            frame.put(self.LEG_FAR, x + 1 + far, 28 + base)
            frame.put(self.LEG, x + near, 28 + base)

    @staticmethod
    def bamboo(frame, x, y, length):
        """Стебель от рта вправо и вверх: length — сколько ещё не съедено."""
        for index in range(length):
            ring = index % 5 == 4
            for dy, tone in ((-1, "k"), (0, "j" if ring else "L"), (1, "J" if ring else "j"), (2, "k")):
                frame.dot(x + index, y - index // 3 + dy, tone)
        end, top = x + length, y - (length - 1) // 3
        frame.put(["k", "k"], end, top)
        if length > 5:
            frame.put(["..kkk", ".kLLk", "kLjk.", ".kk.."], end - 5, top - 5)

    # --- позы -----------------------------------------------------------

    def stand(self, moves=(0, 0, 0, 0), bob=0, eyes="open", mouth="shut", lift=0, nod=(0, 0), tilt=0,
              alert=False, pack=False):
        frame = Frame()
        base = bob - lift
        self.sprout(frame, 3, 12 + base)
        self.tail(frame, 5, 22 + base)
        self.legs(frame, moves, -lift)
        frame.put(self.BODY, 8 + tilt, 20 + base)
        if pack:
            frame.put(PACK, 7 + tilt, 14 + base)
        self.head(frame, 15 + nod[0] + tilt, 9 + nod[1] + base, eyes, mouth, alert=alert)
        return frame

    def waddle(self, step, **look):
        """Идёт вразвалочку."""
        moves, bob, tilt = (
            ((-1, 1, 1, -1), 0, 0), ((0, 0, 0, 0), -1, 1),
            ((1, -1, -1, 1), 0, 0), ((0, 0, 0, 0), -1, -1),
        )[step % 4]
        return self.stand(moves, bob=bob, tilt=tilt, **look)

    def creep(self, step, up):
        """Крадётся на животе: думает, что её не видно."""
        frame = Frame()
        self.sprout(frame, 3, 16)
        self.tail(frame, 5 - step % 2, 25)
        move = (-2, 0, 2, 0)[step]
        self.legs(frame, (move, -move, -move, move))
        frame.put(self.BODY, 8, 22 - step % 2)
        self.head(frame, 15, 15 - 2 * up, "up" if up else "wide")
        return frame

    def reach(self, length, lift, eyes="wide", mouth="shut"):
        """Сидит и медленно тянет лапу к курсору."""
        frame = Frame()
        self.sprout(frame, 0, 13)
        self.tail(frame, 3, 27)
        frame.put(self.SIT, 5, 23)
        self.head(frame, 6, 10, eyes, mouth)
        if length:
            arm = ["k" * length, "B" * (length - 4) + "bbbk", "B" * (length - 4) + "bbbk", "k" * length]
            columns(frame, arm, 18, 24, lambda c: -c * lift // max(length - 1, 1))
            if length > 5:  # раскрытая лапа
                frame.put([".kkkk", "kbbbk", "keebk", "keebk", "kbbbk", ".kkkk"], 13 + length, 23 - lift)
        return frame

    def flop(self, eyes, lift=0, mouth="half"):
        """Плюхнулась на живот."""
        frame = Frame()
        self.sprout(frame, 2, 14)
        self.tail(frame, 0, 24)
        frame.put(self.LIE, 3, 22)
        for x, paw in ((0, "kbbBBk"), (26, "kBBbbk")):
            frame.put(["kkkkkk", paw, "kkkkkk"], x, 29)
        self.head(frame, 12, 18 - lift, eyes, mouth)
        return frame

    def sit(self, eyes="open", mouth="shut", drop=0, side=0, sad=False, arms=None):
        frame = Frame()
        self.sprout(frame, 1, 13)
        self.tail(frame, 5, 27)
        if arms is not None:  # лапы вверх
            frame.put(self.ARM_UP, 3, 18 - arms)
            frame.put(mirrored(self.ARM_UP), 22, 18 - arms)
        frame.put(self.SIT, 8, 23)
        self.head(frame, 8 + side, 10 + drop, eyes, mouth, sad)
        return frame

    def study(self, page, eyes, mouth):
        """Читает и жуёт веточку."""
        frame = self.sit(eyes, mouth)
        frame.put(BOOK[page], 10, 26)
        frame.put(["jjJjj", "...L."] if mouth == "chew" else ["jjJjj", ".L..."], 19, 21)
        return frame

    def sleep(self, breath, zs=(), lift=0, eyes="closed", mouth="shut"):
        frame = Frame()
        self.sprout(frame, 2, 14)
        self.tail(frame, 0, 24)
        frame.put(self.LIE, 3, 22 - breath)
        if breath:
            frame.put(self.LIE[-2:], 3, 30)
        self.head(frame, 14, 18 - lift, eyes, mouth)
        for x, y in zs:
            frame.put(["zzzz", "..z.", ".z..", "zzzz"], x, y)
        return frame

    def hang(self, pose, kick, eyes, mouth):
        frame = Frame()
        self.sprout(frame, 1, 13)
        for x, up in ((9, kick), (18, 1 - kick)):
            frame.put(self.HANG_LEG, x, 26 - up)
        frame.put(self.HANG_BODY, 8, 18)
        for x, up in ((6, 1 - kick), (21, kick)):
            frame.put(self.HANG_PAW, x, 18 - up)
        frame.lean(pose * 0.15, 17)
        self.head(frame, 8, 4, eyes, mouth)
        return frame

    def fly(self, flap):
        frame = Frame()
        self.sprout(frame, 1, 2 + flap)
        for rows, y in ((fox.FLY_ARM, 16 - flap), (fox.FLY_LEG, 25)):
            frame.put(rows, 1, y)
            frame.put(mirrored(rows), 31 - len(rows[0]), y)
        frame.put(self.FLY_BODY, 8, 20)
        self.head(frame, 8, 7 + flap, "open", "open")
        return frame

    def ball(self, eyes="closed", mouth="smile"):
        """Свернулась клубком: в этой позе кувыркается."""
        frame = Frame()
        self.tail(frame, 5, 24)
        frame.put([
            "...kkkkkkkkkkkk...",
            ".kkwwwwwwwwwwwwkk.",
            "kwwwwwwwwwwwwwwwwk",
            "kBBBBwwwwwwwwBBBBk",
            "kBBBBBwwwwwwBBBBBk",
            "kbbbBBwwwwwwBBbbbk",
            "kbbbBkwwwwwwkBbbbk",
            ".kkkkgggggggggkkk.",
            "....kkkkkkkkkk....",
        ], 7, 21)
        self.head(frame, 8, 11, eyes, mouth)
        return frame

    def eat(self, left, mouth="chew", eyes="half", drop=0):
        """Жуёт бамбук, left — сколько осталось."""
        frame = self.sit(eyes, mouth, drop=drop)
        if left:
            self.bamboo(frame, 17, 20 + drop, left)
            frame.put([".kkk", "kbbk", "kBBk", "kBBk"], 20, 20 + drop)
        return frame

    # --- состояния ------------------------------------------------------

    def states(self):
        stand, sit, waddle = self.stand, self.sit, self.waddle
        roll = [self.ball() for _ in range(8)]
        return {
            "stand": ([
                stand(), stand(bob=1), stand(), stand(bob=1, eyes="half"), stand(eyes="closed"),
                stand(bob=1, eyes="half"),
            ], 560),
            "walk": ([waddle(step) for step in range(4)], 210),
            "sleep": ([
                self.sleep(0), self.sleep(0, [(24, 12)]), self.sleep(1, [(24, 11), (28, 6)]),
                self.sleep(1, [(27, 6)]),
            ], 1000),
            "study": ([
                self.study(0, "down", "chew"), self.study(0, "down", "shut"),
                self.study(0, "down", "chew"), self.study(0, "closed", "shut"),
                self.study(1, "down", "chew"), self.study(0, "down", "shut"),
            ], 650),
            "yawn": ([
                sit("half"), sit("closed", "half"), sit("closed", "open", arms=0),
                sit("closed", "open", arms=1), sit("closed", "open", arms=1),
                sit("closed", "half", arms=0), sit("closed"), sit("closed", drop=1),
            ], 280),
            "happy": ([
                sit("happy", "smile", arms=0), sit("happy", "smile", arms=2, side=1),
                sit("happy", "smile", arms=0), sit("happy", "smile", arms=2, side=-1),
            ], 175),
            "notice": ([
                frame for up in (0, 1) for frame in (
                    stand(), *(stand(eyes="up" if up else "wide", nod=(-up, nod), alert=True)
                               for nod in (-1, 0, -1, 0)))
            ], 280),
            "stalk": ([self.creep(step, up) for up in (0, 1) for step in range(4)], 220),
            "poise": ([
                sit("up" if up else "wide", side=side) for up in (0, 1) for side in (0, 1, 1, 0)
            ], 200),
            "catch": ([
                self.reach(0, 0), self.reach(5, 0), self.reach(8, 1), self.reach(11, 3),
                self.reach(14, 5, mouth="half"), self.reach(14, 7, mouth="half"),
                self.reach(14, 5, mouth="half"), self.reach(14, 7, mouth="open"),
            ], 210),
            "proud": ([
                sit(eyes, "smile", arms=arms, side=side)
                for look in ("open", "up") for eyes, arms, side in (
                    ("happy", 1, 0), ("happy", 2, 1), ("happy", 1, 0), ("happy", 2, -1),
                    (look, None, 0), (look, None, 0), ("happy", None, 0), ("happy", None, 0))
            ], 300),
            "flop": ([
                self.flop("closed"), self.flop("closed"), self.flop("closed"), self.flop("half"),
                self.flop("half", 1), sit("wide"), sit("wide"), sit("wide"), sit("wide", side=1),
                sit("half"), sit("half", side=1), sit("closed", drop=1),
            ], 250),
            "watch": ([
                frame for look in ("wide", "up") for frame in (
                    sit(look), sit(look, side=1), sit(look, side=1), sit("half"),
                    sit("closed", drop=1), sit("half", drop=1))
            ], 380),
            "lounge": ([
                self.sleep(0, lift=lift, eyes=eyes, mouth=mouth)
                for look in ("open", "up") for lift, eyes, mouth in (
                    (2, look, "shut"), (2, look, "half"), (2, "half", "shut"), (1, "half", "smile"),
                    (1, "closed", "smile"), (1, "half", "smile"), (0, "closed", "smile"))
            ], 560),
            "hike": ([waddle(step, mouth="smile", pack=True) for step in range(4)], 190),
            "stretch": ([
                sit("half"), sit("closed", arms=0), sit("closed", "half", arms=1),
                sit("closed", "open", arms=3, drop=-1), sit("closed", "open", arms=3, drop=-1),
                sit("closed", "half", arms=2), sit("happy", arms=0), sit("half", "smile"),
            ], 400),
            "sad": ([
                sit("down", drop=2, sad=True), sit("down", drop=2, sad=True),
                sit("closed", drop=3, sad=True), sit("down", drop=3, sad=True),
            ], 700),
            "hang": (self.hangs("half", "shut"), 220),
            "hang_dizzy": (self.hangs("stars", "half"), 170),
            "fly": ([self.fly(0), self.fly(1)], 110),
            "dizzy": ([
                sit("stars", "half", drop=1, side=side) for side in (0, 1, 1, 1, 0, -1, -1, -1)
            ], 130),
            "shake": ([
                stand(bob=2, eyes="closed"), stand(bob=1, eyes="closed"), stand(tilt=1, eyes="closed"),
                stand(tilt=-1, eyes="closed"), stand(tilt=1, eyes="closed"),
                stand(tilt=-1, eyes="closed"), stand(eyes="closed"), stand(eyes="half", mouth="smile"),
            ], 140),
            "petted": ([
                sit("happy", "smile", drop=1 + drop, side=side)
                for drop, side in ((0, 0), (0, 0), (1, 0), (1, 1), (1, 1), (0, 0))
            ], 260),
            "grumble": ([
                self.sleep(0, lift=lift, eyes=eyes, mouth=mouth) for lift, eyes, mouth in (
                    (0, "half", "shut"), (2, "grumpy", "shut"), (2, "grumpy", "half"),
                    (2, "half", "shut"), (2, "closed", "half"), (2, "closed", "open"),
                    (1, "closed", "shut"), (0, "closed", "shut"))
            ], 300),
            "tail": ([  # кувыркается: повороты заданы в rolled
                stand(), stand(bob=1, eyes="closed"), stand(bob=2, nod=(0, 3), eyes="closed"),
                *roll, sit("stars", "smile", side=1), sit("stars", "smile", side=-1),
                sit("happy", "smile", arms=1), sit("happy", "smile", arms=2),
                sit("happy", "smile", arms=1), sit("happy", "smile"), stand(eyes="happy"),
            ], 170),
            "dig": ([  # жуёт бамбук
                sit("open"), self.eat(14, "shut", "open"), self.eat(14, "open", "happy"),
                *(self.eat(left, mouth, eyes, drop)
                  for left, eyes in ((13, "half"), (11, "happy"), (9, "half"), (7, "closed"), (5, "happy"))
                  for mouth, drop in (("chew", 0), ("shut", 1), ("chew", 0), ("shut", 1))),
                self.eat(0, "chew", "happy"), self.eat(0, "shut", "happy", 1),
                self.eat(0, "chew", "happy"), self.eat(0, "shut", "closed", 1),
                self.eat(0, "smile", "happy"),
            ], 200),
            "find": ([  # на чём-то сидит: ёрзает, нащупывает и кладёт монетку перед собой
                sit("half"), sit("closed", drop=1), sit("open"), sit("wide", side=-1), sit("wide", side=1),
                sit("wide", side=-1), sit("down", drop=1), sit("down", drop=2), sit("down", drop=2, side=-1),
                sit("wide"), self.reach(5, 0, "wide", "open"), self.reach(8, 1, "open", "smile"),
                self.reach(8, 0, "happy", "smile"), sit("happy", "smile"), sit("happy", "smile", drop=1),
            ], 260),
            **chest_states(sit),
            "sneeze": ([
                sit("half"), sit("closed"), sit("down"), sit("closed", "half", side=-1),
                sit("closed", "half", side=-1, drop=-1), sit("closed", "open", side=-1, drop=-1),
                sit("closed", "open", side=-2, drop=-1),
                sit("closed", "open", drop=4, side=1, arms=2), sit("closed", "half", drop=4, side=1, arms=1),
                sit("closed", "half", drop=3), sit("closed", drop=1), sit("open"), sit("open", side=1),
                sit("half"), sit("half", "smile"), sit("half"),
            ], 170),
            "butterfly": ([
                stand(), stand(eyes="half"), stand(nod=(0, -1)), stand(nod=(0, -1), mouth="smile"),
                *(waddle(step) for step in range(10)),
                sit("half"), sit("closed"), sit("half", side=1), sit("open", side=1), sit("open"),
                sit("open", "half"), sit("open"), sit("happy", "smile"), sit("happy", "smile", drop=1),
                sit("happy", "smile"), sit("happy", "smile", drop=1), sit("open", "smile"),
                sit("open", side=1), sit("half", side=1),
            ], 200),
            "music": ([
                sit(eyes, "smile", side=side, drop=drop) for side, drop, eyes in (
                    (0, 0, "happy"), (1, 1, "happy"), (0, 0, "happy"), (-1, 1, "happy"),
                    (0, 0, "closed"), (1, 1, "closed"), (0, 0, "closed"), (-1, 1, "closed"))
            ], 300),
        }

    hangs = Cat.hangs

    def effects(self):
        shared = fox.build_effects()
        path = [
            (26, 2), (27, 4), (26, 3), (25, 1), (26, 2), (27, 3), (26, 1), (27, 0), (26, 3), (27, 4),
            (26, 2), (27, 1), (26, 0), (27, 2), (26, 4), (25, 2), (26, 5), (24, 8), (20, 10),
            (17, 13), (14, 15), (14, 15), (14, 16), (14, 15), (14, 16), (18, 9), (23, 4), (27, 1),
        ]
        crumb = [["L"], ["j"]]
        crumbs = [
            effect(*((crumb[i % 2], x, y) for i, (x, y) in enumerate(spots)))
            for spots in (((17, 23), (22, 25)), ((16, 26), (23, 28)), ((15, 29), (20, 24)), ((21, 27), (17, 30)))
        ]
        # Чихает сидя, поэтому облачко ближе, чем у лисёнка.
        puffs = [
            effect((fox.PUFF, 22, 27), (fox.DROP, 27, 27)),
            effect((fox.PUFF, 26, 27), (fox.DROP, 24, 30), (fox.DROP, 30, 26)),
            effect((fox.DROP, 26, 31), (fox.DROP, 30, 30)),
        ]
        names = (
            "hang_dizzy", "dizzy", "petted", "grumble", "music", *fox.hunt_effects(),
            *fox.daily_effects(),
        )
        return {name: shared[name] for name in names} | {
            "find": [effect()] * 3 + [effect((fox.WHAT, 24, 1))] * 3 + [effect()] * 3
            + [effect((fox.BANG, 24, 1))] + [effect((fox.COIN, x, 24)) for x in (17, 21)]
            + fox.coin_flight([]),
            "sneeze": [effect()] * 7 + puffs + [effect()] * 6,
            "dig": [effect()] * 3 + crumbs * 5 + [effect()] * 5,
            "butterfly": [effect((BUTTERFLY[i % 2], x, y)) for i, (x, y) in enumerate(path)],
        }

    turned = {"flop": fox.TURNED["flop"]}
    rolled = {"tail": [0, 0, 0, 0, 1, 2, 3, 0, 1, 2, 3, 0, 0, 0, 0, 0, 0, 0]}  # четверти оборота


def save_strip(path, frames, redraw):
    if path.exists() and not wanted(redraw, path.stem):
        return  # рисунок мог поправить человек
    strip = QImage(SIZE * len(frames), SIZE, QImage.Format.Format_ARGB32)
    strip.fill(0)
    painter = QPainter(strip)
    for index, frame in enumerate(frames):
        painter.drawImage(index * SIZE, 0, frame.image)
    painter.end()
    strip.save(str(path))


def save(animal, redraw):
    folder = OUT / animal.name

    def strips(target):
        target.mkdir(parents=True, exist_ok=True)
        meta = {}
        for name, (frames, frame_ms) in animal.states().items():
            save_strip(target / f"{name}.png", frames, redraw)
            meta[name] = {
                "file": f"{name}.png", "frame_ms": frame_ms,
                "heads": [frame.head for frame in frames],
            }
            if name in fox.POSES:
                meta[name]["poses"] = fox.POSES[name]
            for key in ("turned", "rolled"):
                if name in getattr(animal, key):
                    meta[name][key] = getattr(animal, key)[name]
        return meta

    Style.colors, Style.stage = animal.colors, 1
    states = strips(folder)
    for name, frames in animal.effects().items():
        assert len(frames) == len(states[name]["heads"]), (animal.name, name, len(frames))
        save_strip(folder / f"{name}_over.png", frames, redraw)
        states[name]["over"] = f"{name}_over.png"
    for skill, (light, dark) in ACCENTS.items():
        for Style.stage in (2, 3):
            Style.colors = {**animal.colors, "a": light, "e": dark}
            if Style.stage == 3:
                Style.colors["b"] = dark
            strips(folder / f"{skill}_{Style.stage}")
    path = folder / "animations.json"
    states |= old_states(path, redraw)
    meta = {"frame_size": SIZE, "head_base": HEAD_BASE, "states": states}
    path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(redraw=None, only=None):
    for animal in (Cat(), Panda()):
        if only in (None, animal.name):
            save(animal, redraw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Рисует котёнка и панду")
    parser.add_argument("--redraw", nargs="*", metavar="состояние", help="перерисовать и готовые")
    parser.add_argument("--only", choices=["cat", "panda"], help="только один вид")
    arguments = parser.parse_args()
    main(arguments.redraw, arguments.only)

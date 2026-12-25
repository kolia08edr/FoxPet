"""Рисует временные шапки, предметы и домики в assets/items (PNG 32x32).

Шапки и предметы нарисованы так, будто левый верхний угол головы в точке (8, 11).
Домик занимает весь кадр и виден позади спящего лисёнка.

Запуск: .venv\\Scripts\\python.exe tools\\make_items.py
"""

from pathlib import Path

from PySide6.QtGui import QColor, QImage

SIZE = 32
OUT = Path(__file__).resolve().parent.parent / "assets" / "items"

COLORS = {
    "k": "#3a2130", "r": "#d9444a", "R": "#a32c3a", "w": "#fff3e0", "b": "#3f74c9",
    "B": "#2a4f94", "y": "#ffd23f", "Y": "#d99a1c", "g": "#5aa469", "G": "#3a7549",
    "p": "#8d5bd1", "P": "#623a9c", "n": "#a8703f", "N": "#7a4c2a", "d": "#2b1a28",
    "s": "#b8bccb", "S": "#868ba0", "c": "#8fe0f0",
    "f": "#f59adb", "i": "#cfe8f5", "I": "#8fb9d6", "m": "#ecd2b0", "M": "#c9a77e",
}

# имя: [(рисунок, x, y), ...]
ITEMS = {
    "beanie": [([
        ".....ww.....",
        "....wwww....",
        "...kkkkkk...",
        "..krrrrrrk..",
        ".krrRrrRrrk.",
        "kwwwwwwwwwwk",
        ".kkkkkkkkkk.",
    ], 10, 8)],
    "party_hat": [([
        "....yy....",
        "....kk....",
        "...kbbk...",
        "...kybk...",
        "..kbbbyk..",
        "..kbybbk..",
        ".kbbbybbk.",
        ".kkkkkkkk.",
    ], 11, 7)],
    "top_hat": [([
        "..kkkkkkkk..",
        "..kddddddk..",
        "..kddddddk..",
        "..kddddddk..",
        "..krrrrrrk..",
        "kkkkkkkkkkkk",
        "kddddddddddk",
        "kkkkkkkkkkkk",
    ], 10, 7)],
    "crown": [([
        "k..kk..kk..k",
        "yk.kyyyyk.ky",
        "yykyyyyyykyy",
        "yyyyryybyyyy",
        "YyyyyyyyyyyY",
        "kkkkkkkkkkkk",
    ], 10, 9)],
    "wizard_hat": [([
        "......kkk...",
        ".....kppk...",
        "....kpppk...",
        "....kpypk...",
        "...kpppppk..",
        "..kppyppPk..",
        ".kyyyyyyyyk.",
        "kPPPPPPPPPPk",
        ".kkkkkkkkkk.",
    ], 10, 7)],
    "santa_hat": [([
        "....kkkkk...",
        "..kkrrrrrkk.",
        ".krrrrrrrrrk",
        ".krrRrrRrkkk",
        "krrrrrrrkwwk",
        "kkkkkkkkkwwk",
        "kwwwwwwwwkkk",
        "kwwwwwwwwwwk",
        ".kkkkkkkkkk.",
    ], 10, 7)],
    "wreath": [([
        ".kk..kk..kk.",
        "kffkkyykkffk",
        "kfykywwykyfk",
        "kffggyyggffk",
        "kgGggGGggGgk",
        ".kkkkkkkkkk.",
    ], 10, 10)],
    "headphones": [([
        "....kkkkkkkkkk....",
        "..kkssssssssSSkk..",
        ".ksskkkkkkkkkkSSk.",
        ".ksk..........kSk.",
        ".ksk..........kSk.",
        "kkkk..........kkkk",
        "kbbk..........kbbk",
        "kbbk..........kbbk",
        "kBBk..........kBBk",
        "kkkk..........kkkk",
    ], 7, 10)],
    "captain_hat": [([
        "...kkkkkkkk...",
        ".kkwwwwwwwwkk.",
        "kwwwwwyywwwwwk",
        "kwwwwyyyywwwwk",
        ".kBBBByyBBBBk.",
        ".kbbbbbbbbbbk.",
        "..kddddddddk..",
        "...kkkkkkkk...",
    ], 9, 7)],
    "bandana": [([
        ".kkkkkkkkkkkk.",
        "kggggggggggggk",
        ".kkgwggggwgkk.",
        "...kggwgggk...",
        "....kggwgk....",
        ".....kGGk.....",
        "......kk......",
    ], 9, 23)],
    "bell": [([
        ".kkkkkkkkkk.",
        "krrrrrrrrrrk",
        ".kkkkkkkkkk.",
        "....kyyk....",
        "...kywyyk...",
        "...kYyyYk...",
        "....kkkk....",
    ], 10, 23)],
    "star": [([
        "s........s",
        ".s......s.",
        "..s.kk.s..",
        ".kkkyykkk.",
        ".kyywyyyk.",
        "..kyyyyk..",
        "..kykkyk..",
        "...k..k...",
    ], 11, 23)],
    "scarf": [([
        ".kkkkkkkkkkkk.",
        "krrrwrrrwrrrrk",
        ".kkkkkkkkRrkk.",
        "........krrk..",
        "........kwwk..",
        "........krrk..",
        ".........kk...",
    ], 9, 23)],
    "glasses": [([
        "kkkkk..kkkkk",
        "kc.wkkkkc.wk",
        "k...k..k...k",
        "k...k..k...k",
        "kkkkk..kkkkk",
    ], 11, 16)],
    "bow_tie": [([
        "kk....kk",
        "kbkkkkbk",
        "kbbkkbbk",
        "kBkkkkBk",
        "kk....kk",
    ], 12, 23)],
    "medal": [([
        ".bb....bb.",
        "..bb..bb..",
        "...bbbb...",
        "...kyyk...",
        "..kyywyk..",
        "..kYyyyk..",
        "...kYYk...",
        "....kk....",
    ], 11, 22)],
}


def pitched(roof, roof_shade, wall, wall_shade, flag=None):
    """Домик с двускатной крышей и тёмным входом."""
    grid = [["."] * SIZE for _ in range(SIZE)]
    for y in range(3, 16):
        half = (y - 2) * 16 // 13
        for x in range(16 - half, 16 + half):
            edge = x in (16 - half, 15 + half) or y == 15
            grid[y][x] = "k" if edge else (roof_shade if y % 4 == 3 else roof)
    for y in range(16, SIZE):
        for x in range(2, 30):
            edge = x in (2, 29) or y == SIZE - 1
            grid[y][x] = "k" if edge else (wall_shade if y % 4 == 3 else wall)
    for y in range(18, SIZE):
        inset = 2 if y == 18 else 1 if y == 19 else 0
        for x in range(6 + inset, 26 - inset):
            grid[y][x] = "d"
    if flag:
        for y in range(0, 4):
            grid[y][16] = "k"
        for x in (17, 18, 19):
            grid[0][x] = grid[1][x] = flag
    return ["".join(row) for row in grid]


def castle():
    grid = [["."] * SIZE for _ in range(SIZE)]
    for y in range(8, SIZE):
        for x in range(1, 31):
            tooth = y < 11 and (x - 1) // 3 % 2
            if tooth:
                continue
            edge = x in (1, 30) or y in (8, SIZE - 1)
            grid[y][x] = "k" if edge else ("S" if (y + (x // 5 % 2) * 2) % 4 == 0 else "s")
    for y in range(17, SIZE):
        inset = max(0, 19 - y)
        for x in range(6 + inset, 26 - inset):
            grid[y][x] = "d"
    for y in range(1, 8):
        grid[y][15] = "k"
    for y, row in enumerate(("rrrrr", "rrrr.", "rrrrr"), 1):
        for x, color in enumerate(row, 16):
            grid[y][x] = color
    return ["".join(row) for row in grid]


def igloo():
    """Купол из снежных блоков."""
    grid = [["."] * SIZE for _ in range(SIZE)]
    for y in range(4, SIZE):
        half = round(15 * (1 - ((SIZE - 1 - y) / 28) ** 2.4) ** 0.5)
        for x in range(16 - half, 16 + half):
            seam = y % 5 == 0 or (x + (y // 5 % 2) * 4) % 8 == 0
            grid[y][x] = "I" if seam else "i"
    outline(grid)
    doorway(grid)
    return ["".join(row) for row in grid]


def mushroom():
    """Гриб: круглая шляпка в крапинку и толстая ножка с входом."""
    grid = [["."] * SIZE for _ in range(SIZE)]
    for y in range(16, SIZE):
        for x in range(4, 28):
            grid[y][x] = "M" if x > 25 or y == 17 else "m"
    for y in range(2, 17):
        half = round(16 * (1 - ((16 - y) / 15) ** 2.2) ** 0.5)
        for x in range(16 - half, 16 + half):
            grid[y][x] = "P" if y > 14 else "p"
    for left, top in ((8, 6), (15, 4), (21, 8), (4, 11), (13, 10), (26, 12)):
        for y in range(top, top + 3):
            for x in range(left, left + 3):
                if grid[y][x] == "p" and (x - left, y - top) not in ((0, 0), (2, 0), (0, 2), (2, 2)):
                    grid[y][x] = "w"
    outline(grid)
    doorway(grid)
    return ["".join(row) for row in grid]


def outline(grid):
    """Обводит рисунок тёмным контуром по его крайним точкам."""
    def empty(x, y):
        return not (0 <= x < SIZE and 0 <= y < SIZE) or grid[y][x] == "."

    edge = [
        (x, y) for y in range(SIZE) for x in range(SIZE) if grid[y][x] != "."
        and (empty(x - 1, y) or empty(x + 1, y) or empty(x, y - 1) or empty(x, y + 1))
    ]
    for x, y in edge:
        grid[y][x] = "k"


def doorway(grid):
    for y in range(18, SIZE):
        inset = 2 if y == 18 else 1 if y == 19 else 0
        for x in range(6 + inset, 26 - inset):
            grid[y][x] = "d"


ITEMS["igloo"] = [(igloo(), 0, 0)]
ITEMS["mushroom"] = [(mushroom(), 0, 0)]
ITEMS["tent"] = [(pitched("g", "G", "g", "G", "y"), 0, 0)]
ITEMS["cabin"] = [(pitched("r", "R", "n", "N"), 0, 0)]
ITEMS["castle"] = [(castle(), 0, 0)]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, parts in ITEMS.items():
        image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
        image.fill(0)
        for rows, left, top in parts:
            for y, row in enumerate(rows, top):
                for x, color in enumerate(row, left):
                    if color != "." and 0 <= x < SIZE and 0 <= y < SIZE:
                        image.setPixelColor(x, y, QColor(COLORS[color]))
        image.save(str(OUT / f"{name}.png"))


if __name__ == "__main__":
    main()

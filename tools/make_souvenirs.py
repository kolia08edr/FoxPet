"""Рисует сувениры из походов в assets/souvenirs (PNG 16x16).

Запуск: .venv\\Scripts\\python.exe tools\\make_souvenirs.py
Готовые рисунки не трогает, дорисовывает только недостающие.
"""

from pathlib import Path

from PySide6.QtGui import QColor, QImage

SIZE = 16
OUT = Path(__file__).resolve().parent.parent / "assets" / "souvenirs"

COLORS = {
    "k": "#3a2130", "n": "#a8703f", "N": "#7a4c2a", "l": "#cf9a5e", "w": "#fff3e0", "b": "#3f74c9",
    "B": "#2a4f94", "c": "#8fc3f5", "p": "#f3a9a0", "P": "#d4776f", "g": "#5aa469", "G": "#3a7549",
    "L": "#8fd07f", "y": "#ffd23f", "Y": "#d99a1c", "o": "#f08a24", "O": "#b85a12", "s": "#b8bccb",
    "S": "#868ba0", "i": "#dff1fb", "r": "#d9444a", "m": "#ecd2b0", "M": "#c9a77e", "v": "#b9a4f0",
    "V": "#7f68c4",
}

SOUVENIRS = {
    "cone": [
        "......kk........", ".....kNNk.......", "....kNnnNk......", "...knlnnlnk.....",
        "...kNnNNnNk.....", "..knlnnnnlnk....", "..kNnNnnNnNk....", ".knlnnlnnlnnk...",
        ".kNnNnNnnNnNk...", ".knlnnlnnlnnk...", ".kNnNnNnnNnNk...", "..knlnnnnlnk....",
        "..kNnNNnNnNk....", "...kkNnnNkk.....", ".....kkkk.......", "................",
    ],
    "feather": [
        "...........kkk..", ".........kkcck..", "........kccbck..", ".......kcbbwck..",
        "......kcbbwbck..", ".....kcbbwbbk...", ".....kbbwbbck...", "....kcbwbbbk....",
        "....kbwbbBk.....", "...kcwbbBk......", "...kwbBBk.......", "..kwkkkk........",
        "..kwk...........", ".kwk............", ".kk.............", "................",
    ],
    "shell": [
        "................", ".....kkkkkk.....", "...kkpwppwpkk...", "..kpwppwpwppwk..",
        ".kpwpPwppwPpwpk.", ".kwppPwppwPppwk.", "kppwpPwppwPpwppk", "kpPwpPwppwPpwPpk",
        "kpPwpPwppwPpwPpk", ".kPpwPwppwPwpPk.", ".kpPwPpwwpPwPpk.", "..kpPwPwwPwPpk..",
        "...kkpPwwPpkk...", "....kkPppPkk....", "...kpwpkkpwpk...", "....kkk..kkk....",
    ],
    "clover": [
        "................", "...kkk...kkk....", "..kLggk.kgLgk...", ".kLgLggkgLgLgk..",
        ".kggLLgkgLLggk..", ".kggggLgLgggGk..", "..kggggGgggGk...", "...kkgGGGgkk....",
        "..kggLgGgLggk...", ".kggLLggkLLggk..", ".kgLgggGkggLgk..", ".kGgggGkGkgGGk..",
        "..kGGGk.kGkkk...", "...kkk...kGk....", "..........kGk...", "...........kk...",
    ],
    "coin": [
        "................", "....kkkkkkk.....", "..kkyyyyyyykk...", ".kyywwyyyyyYyk..",
        ".kywyYYYYYyYyk..", "kywyYyykyyYyyYk.", "kyyyYykkkyYyyYk.", "kyyyYyyykyYyyYk.",
        "kyyyYykkkyYyyYk.", "kyyyYykyyyYyyYk.", "kyyyYykkkyYyyYk.", ".kyyyYYYYYyyYk..",
        ".kyYyyyyyyyYYk..", "..kkYYYYYYYkk...", "....kkkkkkk.....", "................",
    ],
    "amber": [
        "................", ".....kkkkkk.....", "...kkoyyyook....", "..koyywyyoook...",
        ".koywwyyyyoook..", ".koywyyykyyooOk.", "koyyyykkkkyooOk.", "koyyyyykkyyyoOk.",
        "kooyykkkkkkyoOk.", "kooyyyykkyyooOk.", "koooyykyykyooOk.", ".kooooyyyooooOk.",
        ".kOoooooooooOk..", "..kOOooooooOk...", "...kkOOOOOkk....", ".....kkkkk......",
    ],
    "fireflies": [
        "....kkkkkkkk....", "...knlnnnnlnk...", "...kNNNNNNNNk...", "....kkkkkkkk....",
        "...kiiiiiiiik...", "..kiwiiiiiiiik..", "..kiwiyyiiiiik..", "..kiiywwyiiiik..",
        "..kiiiyyiiyiik..", "..kiiiiiiywyik..", "..kiyiiiiiyiik..", "..kywyiiiiiiik..",
        "..kiyiiiLiiLik..", "..kgLgLgLggLgk..", "...kGgGgGgGGk...", "....kkkkkkkk....",
    ],
    "compass": [
        "......kkk.......", ".....kyYyk......", "....kkkkkkk.....", "..kkyyyyyyykk...",
        ".kyywwwwwwwyyk..", ".kywwwwkwwwwyk..", "kywwwwwwwwrwwyk.", "kywwwwwwrrwwwYk.",
        "kywkwwwkrwwkwYk.", "kywwwwbbkwwwwYk.", "kywwwbbwwwwwwYk.", ".kywbwwwwwwwYk..",
        ".kyywwwkwwwYYk..", "..kkyYYYYYYkk...", "....kkkkkkk.....", "................",
    ],
    "map": [
        "................", ".kkk.......kkk..", "kmmmkkkkkkkmmmk.", "kMmkmmmmmmmkmMk.",
        ".kkmmmGmmmmmkk..", "..kmmGGGmmmmk...", "..kmGGGGGmbmk...", "..kmmmNmmbbbk...",
        "..kmmmmmmmbmk...", "..kmNmmNmmmmk...", "..kmmmmmmNmmk...", "..kmmmmmrmrmk...",
        ".kkmmmmmmrmmkk..", "kmmkmmmmrmrkmmk.", "kMMmkkkkkkkmMMk.", ".kkk.......kkk..",
    ],
    "moonstone": [
        "................", "......kkkk......", "....kkiiwwkk....", "...kviiiiwwvk...",
        "..kviiiiiiwivk..", "..kviiwiiiiivk..", ".kVviiiiiiiivVk.", ".kVvviiiiiivvVk.",
        ".kVvviiviiivvVk.", ".kVVvvviivvvVVk.", "..kVVvvvvvvVVk..", "..kVVVvvvvVVVk..",
        "...kVVVVVVVVk...", "....kkVVVVkk....", "......kkkk......", "................",
    ],
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in SOUVENIRS.items():
        path = OUT / f"{name}.png"
        if path.exists():
            continue  # рисунок мог поправить человек
        assert len(rows) == SIZE and all(len(row) == SIZE for row in rows), name
        image = QImage(SIZE, SIZE, QImage.Format.Format_ARGB32)
        image.fill(0)
        for y, row in enumerate(rows):
            for x, color in enumerate(row):
                if color != ".":
                    image.setPixelColor(x, y, QColor(COLORS[color]))
        image.save(str(path))


if __name__ == "__main__":
    main()

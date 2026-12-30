"""Стили программы: только цвета и размеры. Как ими красят окна, см. fox/ui/theme.py.

Новый стиль — это ещё одна запись в STYLES и его название в разделе [style] файлов языка.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Theme:
    """Один вид окон. Размеры в логических пикселях."""

    dark: bool
    window: str
    text: str
    muted: str  # второстепенный текст
    card: str  # фон блока, меню и подсказок
    track: str  # пустая часть полоски, поля ввода
    accent: str  # заполненная часть полоски, включённая галочка, выбранная строка
    on_accent: str  # текст поверх accent
    mark: str  # рамка фокуса и линия активной вкладки
    button: str
    button_text: str
    sky: str
    ground: str
    ground_text: str
    plate: str  # подложка под рисунки вещей: тёмные очки на ней видны
    line: str = ""  # линия между разделами вместо карточек
    frame: str = ""  # рамка карточки со срезанными углами
    shine: str = ""  # светлая линия сверху внутри рамки
    edge: str = ""  # нижняя кромка кнопки
    segment: int = 0  # ширина деления полоски, 0 — полоска сплошная
    card_radius: int = 16
    radius: int = 10
    padding: tuple = (24, 20, 20)  # поля блока: по бокам, сверху, снизу
    tab_plate: bool = True  # активная вкладка на плашке, иначе подчёркнута
    heading_font: str = ""  # свой шрифт заголовков и вкладок
    title_size: int = 24
    section_size: int = 14
    tab_size: int = 13


@dataclass(frozen=True)
class Style:
    dark: Theme
    light: Theme | None = None  # None — стиль всегда тёмный и за темой Windows не следует

    def theme(self, dark):
        return self.dark if dark or self.light is None else self.light


STYLES = {
    "warm": Style(
        light=Theme(
            dark=False, window="#f4ebe4", text="#3a2130", muted="#735e68", card="#fffaf4",
            track="#efe1d6", accent="#f0a064", on_accent="#3a2130", mark="#b9561b",
            button="#f8dcc6", button_text="#6b3417", sky="#dfeaf0", ground="#cfe0c4",
            ground_text="#3a2130", plate="#f4ebe4",
        ),
        dark=Theme(
            dark=True, window="#2a2027", text="#fbeee6", muted="#c6b3bb", card="#3a2d36",
            track="#54434e", accent="#b9581a", on_accent="#ffffff", mark="#f0a064",
            button="#5c4550", button_text="#ffe3cf", sky="#4d5a72", ground="#3f5140",
            ground_text="#fbeee6", plate="#d9c6bd",
        ),
    ),
    "strict": Style(dark=Theme(
        dark=True, window="#1e1c22", text="#f1ecef", muted="#aaa1aa", card="#1e1c22",
        track="#39353f", accent="#b9561b", on_accent="#ffffff", mark="#e8792c",
        button="#39353f", button_text="#f1ecef", sky="#4b4759", ground="#39353f",
        ground_text="#f1ecef", plate="#b8b0b8", line="#35313a",
        card_radius=4, radius=4, padding=(0, 16, 2), tab_plate=False,
    )),
    "pixel": Style(dark=Theme(
        dark=True, window="#2f2440", text="#fff3df", muted="#bfaccf", card="#43335a",
        track="#241a33", accent="#b84e1a", on_accent="#fff3df", mark="#f08a42",
        button="#6a4f8c", button_text="#fff3df", sky="#5b7fa8", ground="#5d8a4a",
        ground_text="#140c1e", plate="#b9a5c9", frame="#1c1328", shine="#5b4778",
        edge="#3f2d58", segment=12, card_radius=0, radius=0, padding=(24, 21, 18),
        heading_font="Press Start 2P", title_size=19, section_size=12, tab_size=10,
    )),
}
DEFAULT = "warm"


def known(style):
    """Стиль могли убрать или база побывала в более новой версии."""
    return style if style in STYLES else DEFAULT


def _light(color):
    parts = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(one, other):
    """Контраст двух цветов по WCAG: от 1 до 21."""
    low, high = sorted((_light(one), _light(other)))
    return (high + 0.05) / (low + 0.05)


def blend(one, other, share):
    """Цвет между двумя: 0 — первый, 1 — второй."""
    return "#" + "".join(
        f"{round(int(one[i:i + 2], 16) * (1 - share) + int(other[i:i + 2], 16) * share):02x}"
        for i in (1, 3, 5)
    )

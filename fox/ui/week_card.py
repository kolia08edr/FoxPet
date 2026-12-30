"""Карточка итогов недели. Она же сохраняется картинкой, поэтому рисуется целиком здесь.

Программ, сайтов, окон, имени пользователя и путей на ней нет: рисуются только числа из Week.
"""

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from fox.core.i18n import day_text, grouped, number, tr, week_text, weekday
from fox.core.skills import Skill, skill_name
from fox.core.text import format_brief
from fox.core.week import comparison, headline
from fox.ui.sprites import load_animations

WIDTH = 600
MARGIN = 40
PET = 112
SHARPNESS = 2  # во столько раз картинка в файле крупнее, чем в окне


@dataclass(frozen=True)
class Colors:
    paper: str
    text: str
    muted: str
    accent: str
    soft: str
    line: str


LIGHT = Colors("#fffaf4", "#3a2130", "#87727b", "#e8772e", "#f6c9a4", "#efe3d8")
DARK = Colors("#2b2327", "#f8eee5", "#b3a2a8", "#f08a42", "#7d4d30", "#43373c")


def colors_for(palette):
    dark = palette.color(QPalette.ColorRole.Window).lightness() < 128
    return DARK if dark else LIGHT


class Card:
    """Раскладка сверху вниз. Высота зависит от того, что известно о неделе."""

    def __init__(self, week, looks, colors):
        """looks — Look каждого питомца, которого видно: один или два."""
        self._week = week
        self._looks = looks
        self._colors = colors
        self._parts = [(self._top, 132), (self._days, 192)]
        if week.skills is not None:
            self._parts.append((self._skills, 104))
        self._parts.append((self._numbers, 60))
        if week.since:
            self._parts.append((self._note, 36))
        self.size = QSize(WIDTH, 2 * MARGIN + sum(height for _, height in self._parts) - 8)

    def image(self):
        image = QImage(self.size * SHARPNESS, QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(SHARPNESS)
        painter = QPainter(image)
        self.draw(painter, SHARPNESS)
        painter.end()
        return image

    def draw(self, painter, ratio):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(QRectF(0, 0, WIDTH, self.size.height()), QColor(self._colors.paper))
        self._ratio = ratio
        top = MARGIN
        for part, height in self._parts:
            part(painter, top)
            top += height

    # --- части ------------------------------------------------------------

    def _top(self, painter, top):
        week, colors = self._week, self._colors
        room = WIDTH - 2 * MARGIN - PET * len(self._looks) - 12
        self._text(painter, MARGIN, top, room, week_text(week.monday), 10, colors.muted)
        self._text(painter, MARGIN, top + 20, room, format_brief(week.total), 27, colors.text, True)
        line = tr("week.useful")
        if compared := comparison(week):
            line += f", {compared}"
        bottom = self._text(painter, MARGIN, top + 66, room, line, 10, colors.muted)
        self._text(painter, MARGIN, bottom + 4, room, headline(week), 10, colors.text)
        left = WIDTH - MARGIN - PET * len(self._looks) + 8
        for index, look in enumerate(self._looks):
            state = "happy" if week.total else "sleep"
            strip = load_animations(round(PET * self._ratio), look)[state]
            facing = 1 if index == 0 and len(self._looks) > 1 else -1  # двое смотрят друг на друга
            frame = strip.frame(0, facing)
            frame.setDevicePixelRatio(self._ratio)
            painter.drawPixmap(QPointF(left + index * PET, top - 14), frame)

    def _days(self, painter, top):
        week, colors = self._week, self._colors
        step, high = (WIDTH - 2 * MARGIN) / 7, 112
        most = max(max(week.useful), 3600)  # час занимает место, даже если неделя пустая
        floor = top + 24 + high
        for index, seconds in enumerate(week.useful):
            left = MARGIN + index * step
            bar = QRectF(left + step * 0.2, floor, step * 0.6, 0)
            tall = max(seconds / most * high, 3)
            bar.setTop(floor - tall)
            painter.setPen(Qt.PenStyle.NoPen)
            color = colors.accent if index == week.best else colors.soft if seconds else colors.line
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(bar, min(5, tall / 2), min(5, tall / 2))
            day = week.monday.fromordinal(week.monday.toordinal() + index)
            self._text(painter, left, floor + 8, step, weekday(day), 9, colors.muted, middle=True)
            if seconds >= 60:
                text = (
                    tr("week.hours", n=number(seconds / 3600, 1)) if seconds >= 3600
                    else format_brief(seconds)
                )
                self._text(painter, left - 6, floor - tall - 19, step + 12, text, 8, colors.muted,
                           middle=True)

    def _skills(self, painter, top):
        colors, grown = self._colors, self._week.skills
        self._text(painter, MARGIN, top, 300, tr("week.skills"), 10, colors.muted)
        most, half = max([*grown.values(), 1]), (WIDTH - 2 * MARGIN - 32) / 2
        for index, skill in enumerate(Skill):
            left = MARGIN + index % 2 * (half + 32)
            line = top + 26 + index // 2 * 32
            amount = grown.get(skill, 0)
            self._text(painter, left, line, half, skill_name(skill), 10, colors.text)
            gained = tr("week.skill", n=grouped(round(amount))) if round(amount) else "0"
            self._text(painter, left, line, half, gained, 10, colors.muted, right=True)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(colors.line))
            painter.drawRoundedRect(QRectF(left, line + 20, half, 4), 2, 2)
            if round(amount):
                painter.setBrush(QColor(colors.accent))
                painter.drawRoundedRect(QRectF(left, line + 20, max(half * amount / most, 4), 4), 2, 2)

    def _numbers(self, painter, top):
        week, colors = self._week, self._colors
        shown = [
            (name, value) for name, value in (
                ("coins", week.coins), ("streak", week.streak), ("quests", week.quests),
                ("trips", week.trips),
            ) if value is not None
        ]
        step = (WIDTH - 2 * MARGIN) / len(shown)
        for index, (name, value) in enumerate(shown):
            left = MARGIN + index * step
            self._text(painter, left, top + 6, step - 8, grouped(value), 17, colors.text, True)
            self._text(painter, left, top + 36, step - 8, tr(f"week.{name}", n=value), 9, colors.muted)

    def _note(self, painter, top):
        text = tr("week.since", day=day_text(self._week.since))
        self._text(painter, MARGIN, top + 14, WIDTH - 2 * MARGIN, text, 8, self._colors.muted)

    @staticmethod
    def _text(painter, left, top, width, text, points, color, bold=False, middle=False, right=False):
        """Пишет с переносом по словам. Возвращает, где текст закончился."""
        font = QFont(QApplication.font())
        font.setPixelSize(round(points * 4 / 3))  # картинка не зависит от масштаба экрана
        font.setBold(bold)
        painter.setFont(font)
        painter.setPen(QColor(color))
        align = (
            Qt.AlignmentFlag.AlignHCenter if middle else Qt.AlignmentFlag.AlignRight if right
            else Qt.AlignmentFlag.AlignLeft
        )
        flags = align | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap
        box = QFontMetricsF(font).boundingRect(QRectF(left, top, width, 1000), flags, text)
        painter.drawText(QRectF(left, top, width, box.height() + 1), flags, text)
        return top + box.height()


class CardView(QWidget):
    """Карточка в окне."""

    def __init__(self):
        super().__init__()
        self.card = None

    def show_card(self, card):
        self.card = card
        self.setFixedSize(card.size)
        self.update()

    def paintEvent(self, event):
        if self.card:
            painter = QPainter(self)
            self.card.draw(painter, self.devicePixelRatioF())

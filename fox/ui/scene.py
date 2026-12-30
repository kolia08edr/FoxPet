"""Сценка: небо, земля и питомцы, которые делают то же, что сейчас на экране."""

import time
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath
from PySide6.QtWidgets import QSizePolicy, QWidget

from fox.core.i18n import tr
from fox.core.pet import State
from fox.core.scene import Stroll, places
from fox.ui import theme
from fox.ui.blocks import FRAME, paint_panel
from fox.ui.sprites import load_animations

HEIGHT, GROUND = 150, 26
PET = 128  # масштаб 4: точка рисунка — четыре логических пикселя
FEET = 4  # лапы чуть ниже края земли
IDLE_MS = 700  # как часто проверять, не вернулся ли кто, если рисовать некого
WALKS = {State.WALK, State.HIKE}


@dataclass
class _Part:
    """Что запомнено о питомце между кадрами."""

    state: State | None = None
    since: float = 0.0
    index: int = 0
    stroll: Stroll = field(default_factory=Stroll)


class Scene(QWidget):
    """cast() возвращает [Actor]. Пока сценку не видно, она ничего не делает."""

    def __init__(self, cast):
        super().__init__()
        self._cast = cast
        self._parts = {}  # вид питомца -> _Part
        self._actors = []
        self._strips = {}  # (внешность, состояние, масштаб) -> Animation
        self.setFixedHeight(HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._tick)

    @property
    def actors(self):
        return self._actors

    def showEvent(self, event):
        super().showEvent(event)
        self._tick()

    def hideEvent(self, event):
        self._timer.stop()
        self._strips = {}  # картинки нужны только на экране
        super().hideEvent(event)

    def wake(self):
        """Окно развернули. Qt об этом вложенным виджетам не сообщает."""
        if self.isVisible():
            self._timer.start(0)

    def refresh(self):
        """Показать перемены сразу, не дожидаясь следующего кадра."""
        if self._timer.isActive():
            self._tick()

    def _strip(self, actor):
        ratio = self.devicePixelRatioF()
        key = actor.look, actor.shown, ratio
        if key not in self._strips:
            name = actor.shown.value
            strip = load_animations(round(PET * ratio), actor.look, only=name)[name]
            for picture in strip.right + strip.left:
                picture.setDevicePixelRatio(ratio)
            self._strips = {k: v for k, v in self._strips.items() if k[0] == actor.look or any(
                k[0] == other.look for other in self._actors
            )}
            self._strips[key] = strip
        return self._strips[key]

    def _tick(self):
        if not self.isVisible() or self.window().isMinimized():
            return
        now = time.monotonic()
        old, self._actors = self._actors, self._cast()
        changed, wait = old != self._actors, IDLE_MS
        for actor in self._actors:
            if actor.away:
                continue
            part = self._parts.setdefault(actor.look.body, _Part())
            if part.state is not actor.shown:
                part.state, part.since, part.index = actor.shown, now, 0
                changed = True
            frame_ms = self._strip(actor).frame_ms
            elapsed = int((now - part.since) * 1000)
            index = elapsed // frame_ms
            if index != part.index:
                part.index = index
                changed = True
                if actor.shown in WALKS:
                    part.stroll.step()
            wait = min(wait, frame_ms - elapsed % frame_ms)
        if changed:
            self.update()
        self._timer.start(max(wait, 15))

    def paintEvent(self, event):
        look = theme.current()
        painter = QPainter(self)
        area = QRectF(self.rect())
        paint_panel(painter, area, look.sky)
        if look.frame:
            area.adjust(FRAME, FRAME, -FRAME, -FRAME)
        clip = QPainterPath()
        clip.addRoundedRect(area, look.card_radius, look.card_radius)
        painter.setClipPath(clip)
        floor = self.height() - GROUND
        painter.fillRect(QRectF(0, floor, self.width(), GROUND), QColor(look.ground))
        painter.setPen(QColor(look.ground_text))
        font = painter.font()
        font.setPixelSize(12)
        painter.setFont(font)
        if not self._actors:
            self._write(painter, self.width() / 2, tr("scene.hidden"))
            return
        ratio = self.devicePixelRatioF()
        for actor, middle in zip(self._actors, places(len(self._actors), self.width())):
            if not actor.away:
                part = self._parts[actor.look.body]
                middle += part.stroll.offset
                facing = part.stroll.side if actor.shown in WALKS else actor.facing
                left = round((middle - PET / 2) * ratio) / ratio  # точки остаются чёткими
                painter.drawPixmap(
                    QPointF(left, floor + FEET - PET),
                    self._strip(actor).frame(part.index, facing, actor.pose),
                )
            self._write(painter, middle, actor.caption)

    def _write(self, painter, middle, text):
        width = QFontMetricsF(painter.font()).horizontalAdvance(text) + 4
        frame = FRAME if theme.current().frame else 0
        painter.drawText(
            QRectF(middle - width / 2, self.height() - GROUND + 2, width, GROUND - 2 - frame),
            Qt.AlignmentFlag.AlignCenter, text,
        )

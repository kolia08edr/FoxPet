"""Живые карточки питомцев: окно первого запуска и раздел магазина."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
)

from fox.core.items import Look
from fox.core.text import format_coins
from fox.ui.sprites import load_animations, portrait

SHOW = (("stand", 2), ("walk", 4), ("tail", 1), ("happy", 3), ("dig", 1))  # сколько раз подряд


class LivePicture(QLabel):
    """Питомец, который показывает себя. Пока картинку не видно, ничего не делает."""

    def __init__(self, species, size):
        super().__init__(alignment=Qt.AlignmentFlag.AlignCenter)
        ratio = self.devicePixelRatioF()
        animations = load_animations(round(size * ratio), Look(body=species.body))
        self._frames = []
        for state, times in SHOW:
            animation = animations[state]
            for pixmap in animation.right:
                pixmap.setDevicePixelRatio(ratio)
            self._frames += [(pixmap, animation.frame_ms) for pixmap in animation.right] * times
        self._index = 0
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self._next)
        self.setFixedHeight(size)
        self.setPixmap(self._frames[0][0])

    def _next(self):
        self._index = (self._index + 1) % len(self._frames)
        pixmap, wait = self._frames[self._index]
        self.setPixmap(pixmap)
        self._timer.start(wait)

    def showEvent(self, event):
        super().showEvent(event)
        self._timer.start(self._frames[self._index][1])

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)


class SpeciesCard(QFrame):
    def __init__(self, species, size, text):
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        title = QLabel(species.title, alignment=Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        about = QLabel(species.description, alignment=Qt.AlignmentFlag.AlignCenter)
        about.setWordWrap(True)
        self.button = QPushButton(text)
        layout.addWidget(LivePicture(species, size))
        layout.addWidget(title)
        layout.addWidget(about, stretch=1)
        layout.addWidget(self.button)


class ChoiceWindow(QDialog):
    """Первый запуск: кого растить. species остаётся None, если окно закрыли без выбора."""

    def __init__(self, kinds, change_price):
        super().__init__()
        self.species = None
        self.setWindowTitle("FoxPet")
        self.setWindowIcon(QIcon(portrait(kinds[0].body, 64)))
        layout = QVBoxLayout(self)
        title = QLabel("Кого будете растить?", alignment=Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setPointSize(round(font.pointSize() * 1.6))
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        row = QHBoxLayout()
        self.buttons = {}
        for species in kinds:
            card = SpeciesCard(species, 128, "Выбрать")
            card.setFixedWidth(200)
            card.button.setAutoDefault(False)  # чтобы случайный Enter не выбрал за вас
            card.button.clicked.connect(lambda _=False, chosen=species: self._choose(chosen))
            self.buttons[species.id] = card.button
            row.addWidget(card)
        layout.addLayout(row)
        note = QLabel(
            f"Позже питомца можно сменить в магазине за {format_coins(round(change_price))}.",
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        note.setEnabled(False)
        layout.addWidget(note)

    def _choose(self, species):
        self.species = species
        self.accept()

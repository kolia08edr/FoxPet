"""Живые карточки питомцев: окно первого запуска и раздел магазина."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from fox.core import i18n
from fox.core.i18n import tr
from fox.core.items import Look
from fox.core.text import format_coins
from fox.ui.language_box import LanguageBox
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
        about = QLabel(species.about, alignment=Qt.AlignmentFlag.AlignCenter)
        about.setWordWrap(True)
        self.button = QPushButton(text)
        layout.addWidget(LivePicture(species, size))
        layout.addWidget(title)
        layout.addWidget(about, stretch=1)
        layout.addWidget(self.button)


class ChoiceWindow(QDialog):
    """Первый запуск: кого растить и на каком языке. species остаётся None, если выбора не было."""

    def __init__(self, kinds, change_price):
        super().__init__()
        self.species = None
        self._kinds = kinds
        self._change_price = change_price
        self._content = None
        self.setWindowTitle("FoxPet")
        self.setWindowIcon(QIcon(portrait(kinds[0].body, 64)))
        layout = QVBoxLayout(self)
        self.language_box = LanguageBox()
        self.language_box.chosen.connect(self._switch)
        layout.addWidget(self.language_box, alignment=Qt.AlignmentFlag.AlignRight)
        self._show_cards()

    def _switch(self, language):
        i18n.use(language)
        self._show_cards()

    def _show_cards(self):
        old, self._content = self._content, QWidget()
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel(tr("species.who"), alignment=Qt.AlignmentFlag.AlignCenter)
        font = title.font()
        font.setPointSize(round(font.pointSize() * 1.6))
        font.setBold(True)
        title.setFont(font)
        layout.addWidget(title)
        row = QHBoxLayout()
        self.buttons = {}
        for species in self._kinds:
            card = SpeciesCard(species, 128, tr("species.choose"))
            card.setFixedWidth(200)
            card.button.setAutoDefault(False)  # чтобы случайный Enter не выбрал за вас
            card.button.clicked.connect(lambda _=False, chosen=species: self._choose(chosen))
            self.buttons[species.id] = card.button
            row.addWidget(card)
        layout.addLayout(row)
        note = QLabel(
            tr("species.later", price=format_coins(round(self._change_price))),
            alignment=Qt.AlignmentFlag.AlignCenter,
        )
        note.setEnabled(False)
        layout.addWidget(note)
        if old:
            self.layout().replaceWidget(old, self._content)
            old.hide()
            old.deleteLater()
        else:
            self.layout().addWidget(self._content)

    def _choose(self, species):
        self.species = species
        self.accept()

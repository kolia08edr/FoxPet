"""Походы: раздел на вкладке «Герой» и коллекция сувениров в инвентаре."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from fox.core.text import format_coins, format_duration
from fox.core.trips import LENGTH_NAMES, Length, left_text
from fox.ui.sprites import souvenir_icon

COLUMNS = 5
ICON_SIZE = 48


def confirm_recall(trips, species, parent=None):
    """Переспрашивает, прежде чем прервать поход."""
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle("Поход")
    dialog.setText(f"Позвать {species.names['whom']} домой?")
    dialog.setInformativeText(
        f"До конца похода {left_text(trips.trip.left)}. Если позвать сейчас, "
        f"{species.names['who']} вернётся сразу, но без добычи, а пройденный путь пропадёт."
    )
    recall = dialog.addButton("Позвать домой", QMessageBox.ButtonRole.AcceptRole)
    stay = dialog.addButton("Пусть идёт", QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(stay)
    dialog.setEscapeButton(stay)
    dialog.exec()
    return dialog.clickedButton() is recall


class TripBox(QGroupBox):
    def __init__(self, trips, game):
        super().__init__("Поход")
        self._trips = trips
        self._game = game
        layout = QVBoxLayout(self)
        self.text_label = QLabel()
        self.text_label.setWordWrap(True)
        layout.addWidget(self.text_label)

        self.choice = QWidget()
        row = QHBoxLayout(self.choice)
        row.setContentsMargins(0, 0, 0, 0)
        self.buttons = {}  # Length -> кнопка
        for length in Length:
            rule = trips.rules[length]
            button = QPushButton(
                f"{LENGTH_NAMES[length]}: {format_duration(rule.minutes * 60)}, "
                f"{format_coins(round(rule.coins))}"
            )
            button.clicked.connect(lambda _=False, chosen=length: trips.start(chosen))
            self.buttons[length] = button
            row.addWidget(button)
        layout.addWidget(self.choice)

        self.way = QWidget()
        row = QHBoxLayout(self.way)
        row.setContentsMargins(0, 0, 0, 0)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.recall_button = QPushButton("Позвать домой")
        self.recall_button.clicked.connect(self.recall)
        row.addWidget(self.bar, stretch=1)
        row.addWidget(self.recall_button)
        layout.addWidget(self.way)

        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.hint_label.setEnabled(False)
        layout.addWidget(self.hint_label)
        trips.changed.connect(self.refresh)
        game.species_changed.connect(self.refresh)
        self.refresh()

    def recall(self):
        if self._trips.away and confirm_recall(self._trips, self._game.species, self.window()):
            self._trips.recall()

    def refresh(self, *_):
        trips, species = self._trips, self._game.species
        trip = trips.trip
        self.setVisible(trips.enabled or trips.away or trips.story_waits)
        self.choice.setVisible(trips.enabled and not trips.away)
        self.way.setVisible(trips.away)
        if trips.away:
            self.text_label.setText(f"{species.title} {trip.place}. Осталось {left_text(trip.left)}.")
            self.bar.setValue(int(trip.share * 1000))
            self.bar.setFormat(f"{int(trip.share * 100)}%")
            self.hint_label.setText(
                "Учёт на паузе, поэтому поход стоит." if trips.paused
                else "Поход идёт, пока вы учитесь, творите или наводите порядок."
            )
            return
        if trip is None:
            self.text_label.setText(f"Можно отправить {species.names['whom']} в поход за добычей.")
        elif trips.story_waits:
            self.text_label.setText(f"{species.title} уже дома и скоро всё расскажет.")
        else:
            self.text_label.setText(f"Из прошлого похода: «{trip.story}»\nДобыча: {trips.loot()}.")
        self.hint_label.setText(
            "Время похода — это время учёбы, творчества и порядка. Поход не сгорает: "
            "что не успели сегодня, продолжится завтра. Иногда находится и сувенир."
        )


class SouvenirBox(QGroupBox):
    """Коллекция. Ещё не найденные сувениры видны тенью."""

    def __init__(self, trips):
        super().__init__("Сувениры из походов")
        self._trips = trips
        self._shown = None
        self.cards = {}  # id -> (картинка, подпись)
        grid = QGridLayout(self)
        for index, (item, _) in enumerate(trips.souvenirs()):
            card = QWidget()
            layout = QVBoxLayout(card)
            icon = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
            icon.setFixedHeight(ICON_SIZE)
            title = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            title.setWordWrap(True)
            layout.addWidget(icon)
            layout.addWidget(title, stretch=1)
            self.cards[item.id] = icon, title
            grid.addWidget(card, *divmod(index, COLUMNS))
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        trips.changed.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        souvenirs = self._trips.souvenirs()
        if souvenirs == self._shown:
            return
        self._shown = souvenirs
        for item, number in souvenirs:
            icon, title = self.cards[item.id]
            picture = souvenir_icon(item.id, ICON_SIZE)
            icon.setPixmap(
                picture if number else QIcon(picture).pixmap(picture.size(), QIcon.Mode.Disabled)
            )
            icon.setEnabled(bool(number))
            title.setEnabled(bool(number))
            title.setText(f"{item.title}{f' ×{number}' if number > 1 else ''}" if number else "?")
            title.parentWidget().setToolTip(item.about if number else "Ещё не найден")

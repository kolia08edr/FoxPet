"""Походы: раздел на вкладке «Герой» и коллекция сувениров в инвентаре."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QGridLayout, QLabel, QMenu, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from fox.core.i18n import tr
from fox.core.text import format_brief, format_coins
from fox.core.trips import Length, left_text, length_name
from fox.ui.blocks import Bar, Card, give_role, soften
from fox.ui.quiet import QuietRow
from fox.ui.sprites import souvenir_icon

COLUMNS = 5
ICON_SIZE = 48
PLATE = 60  # подложка под рисунком


def confirm_recall(trips, species, parent=None):
    """Переспрашивает, прежде чем прервать поход."""
    dialog = QMessageBox(parent)
    dialog.setIcon(QMessageBox.Icon.Question)
    dialog.setWindowTitle(tr("trip.title"))
    dialog.setText(tr("trip.ask", whom=species.word("whom")))
    dialog.setInformativeText(
        tr("trip.ask_hint", time=left_text(trips.trip.left), who=species.word("who"))
    )
    recall = dialog.addButton(tr("button.recall"), QMessageBox.ButtonRole.AcceptRole)
    stay = dialog.addButton(tr("trip.stay"), QMessageBox.ButtonRole.RejectRole)
    dialog.setDefaultButton(stay)
    dialog.setEscapeButton(stay)
    dialog.exec()
    return dialog.clickedButton() is recall


def choice_text(length, rule):
    """«Короткий: 25 мин, 10 монет»"""
    return tr(
        "trip.choice", length=length_name(length), time=format_brief(rule.minutes * 60),
        coins=format_coins(round(rule.coins)),
    )


class TripBox(QuietRow):
    """Одна строка. Длительность выбирают в меню кнопки, подробности — в подсказке."""

    def __init__(self, trips, game):
        self._trips = trips
        self._game = game
        self.text_label = soften(QLabel())
        self.send_button = QPushButton(tr("trip.send"))
        super().__init__(tr("trip.title"), self.text_label, button=self.send_button)
        self.bar = Bar(height=8)
        self.bar.setFixedWidth(120)
        self.left_label = QLabel()
        self.recall_button = QPushButton(tr("button.recall"))
        self.recall_button.clicked.connect(self.recall)
        for widget in (self.bar, self.left_label, self.recall_button):
            self.row.addWidget(widget)
        self.menu = QMenu(self.send_button)
        self.choices = {}
        for length in Length:
            action = self.menu.addAction(choice_text(length, trips.rules[length]))
            action.triggered.connect(lambda _=False, chosen=length: trips.start(chosen))
            self.choices[length] = action
        self.send_button.setMenu(self.menu)
        trips.changed.connect(self.refresh)
        game.species_changed.connect(self.refresh)
        self.refresh()

    def recall(self):
        if self._trips.away and confirm_recall(self._trips, self._game.species, self.window()):
            self._trips.recall()

    def refresh(self, *_):
        trips, title = self._trips, self._game.species.title
        trip = trips.trip
        self.setVisible(trips.enabled or trips.away or trips.story_waits)
        self.send_button.setVisible(trips.enabled and not trips.away)
        for widget in (self.bar, self.left_label, self.recall_button):
            widget.setVisible(trips.away)
        if trips.away:
            self.text_label.setText(tr("trip.away", title=title, place=trip.place))
            self.bar.show_share(trip.share)
            self.left_label.setText(left_text(trip.left))
            self.setToolTip(tr("trip.paused" if trips.paused else "trip.goes"))
            return
        lines = [tr("trip.hint")]
        if trip is None:
            self.text_label.setText(tr("trip.never"))
        elif trips.story_waits:
            self.text_label.setText(tr("trip.story_waits", title=title))
        else:
            self.text_label.setText(tr("trip.last", loot=trips.loot()))
            lines.insert(0, tr("trip.last_hint", story=trip.tale))
        self.setToolTip("\n\n".join(lines))


class SouvenirBox(Card):
    """Коллекция. Ещё не найденные сувениры видны тенью."""

    def __init__(self, trips):
        super().__init__(tr("trip.souvenirs"))
        self._trips = trips
        self._shown = None
        self.cards = {}  # id -> (картинка, подпись)
        grid = QGridLayout()
        self.body.addLayout(grid)
        for index, (item, _) in enumerate(trips.souvenirs()):
            card = QWidget()
            layout = QVBoxLayout(card)
            layout.setContentsMargins(0, 0, 0, 0)
            icon = give_role(QLabel(alignment=Qt.AlignmentFlag.AlignCenter), "plate")
            icon.setFixedSize(PLATE, PLATE)
            title = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
            title.setWordWrap(True)
            layout.addWidget(icon, alignment=Qt.AlignmentFlag.AlignHCenter)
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
            title.setText(f"{item.name}{f' ×{number}' if number > 1 else ''}" if number else "?")
            title.parentWidget().setToolTip(item.note if number else tr("trip.unknown"))

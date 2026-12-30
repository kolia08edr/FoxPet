"""Вкладка «Инвентарь»: свои вещи и магазин."""

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from fox.core.i18n import number, tr
from fox.core.items import kind_name
from fox.core.species import change_refusal
from fox.core.text import format_coins
from fox.ui.blocks import Card, Page, give_role, hint_label
from fox.ui.species_cards import SpeciesCard
from fox.ui.sprites import item_icon
from fox.ui.trip_box import SouvenirBox

COLUMNS = 4
ICON_SIZE = 64
PLATE = 80  # подложка под рисунком


class InventoryTab(Page):
    def __init__(self, game, focus=None, trips=None):
        super().__init__()
        self._game = game
        self._focus = focus
        self._trips = trips
        self._shown_pets = None
        self.species_buttons = {}  # id вида -> кнопка смены главного питомца
        self.second_buttons = {}  # то же для второго
        self._shown_owned = None
        self.buttons = {}  # id вещи -> кнопка

        layout = self.column
        purse = Card()
        self.coins_label = give_role(QLabel(), "title")
        purse.body.addWidget(self.coins_label)
        purse.body.addWidget(hint_label(tr("inventory.hint")))
        layout.addWidget(purse)

        self.empty_label = QLabel(tr("inventory.empty"))
        self._own_grid = self._add_box(layout, tr("inventory.own"), self.empty_label)
        if trips:
            self.souvenir_box = SouvenirBox(trips)
            layout.addWidget(self.souvenir_box)
        self._shop_grid = self._add_box(layout, tr("inventory.shop"))
        self.species_box, self.species_hint, self._species_row = self._add_pets(
            layout, tr("species.change")
        )
        self.second_box, self.second_hint, self._second_row = self._add_pets(
            layout, tr("pair.second")
        )
        layout.addStretch()
        game.changed.connect(self.refresh)
        if focus:
            focus.active_changed.connect(self.refresh)
        if trips:
            trips.departed.connect(self.refresh)
            trips.returned.connect(self.refresh)

    @staticmethod
    def _add_pets(layout, title):
        box, hint, row = Card(title), hint_label(), QHBoxLayout()
        row.setSpacing(24)
        box.body.addWidget(hint)
        box.body.addLayout(row)
        layout.addWidget(box)
        box.hide()  # появится, если есть из кого выбирать
        return box, hint, row

    @staticmethod
    def _add_box(layout, title, *extra):
        box = Card(title)
        for widget in extra:
            box.body.addWidget(widget)
        grid = QGridLayout()
        grid.setVerticalSpacing(20)
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        box.body.addLayout(grid)
        layout.addWidget(box)
        return grid

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        coins, owned = self._game.coins(), self._game.owned()
        self.coins_label.setText(format_coins(coins))
        self._refresh_species()
        if set(owned) != self._shown_owned:
            self._shown_owned = set(owned)
            self._rebuild(owned)
        for item in self._game.items:
            button = self.buttons[item.id]
            if item.id in owned:
                button.setText(tr("inventory.take_off" if owned[item.id] else "inventory.use"))
            elif item.gift:
                button.setText(tr("inventory.gift"))
                button.setEnabled(False)
            elif item.rare:
                button.setText(tr("inventory.rare"))
                button.setEnabled(False)
            else:
                button.setText(tr("inventory.buy", price=number(item.price)))
                button.setEnabled(coins >= item.price)

    # --- питомцы ----------------------------------------------------------

    def show_second(self):
        """Прокручивает к выбору второго питомца."""
        QTimer.singleShot(0, self, lambda: self.ensureWidgetVisible(self.second_box))

    def _refusal(self, price):
        focusing = self._focus is not None and self._focus.active
        away = self._trips is not None and self._trips.away
        return change_refusal(price, self._game.coins(), focusing, away)

    @property
    def _second_price(self):
        return self._game.change_price if self._game.second else 0

    def _refresh_species(self):
        game = self._game
        others = [kind for kind in game.kinds if kind not in (game.main, game.second)]
        if (game.main, game.second) != self._shown_pets:
            self._shown_pets = game.main, game.second
            price = tr("species.change_for", price=number(game.change_price))
            self.species_buttons = self._show_kinds(self._species_row, others, price, self._change)
            self.second_buttons = self._show_kinds(
                self._second_row, others, price if game.second else tr("pair.free"),
                self._choose_second,
            )
            self.species_box.setVisible(bool(others))
            self.second_box.setVisible(bool(others))
        for buttons, hint, price, usual in (
            (self.species_buttons, self.species_hint, game.change_price, "species.kept"),
            (self.second_buttons, self.second_hint, self._second_price,
             "pair.kept" if game.second else "pair.free_hint"),
        ):
            refusal = self._refusal(price)
            hint.setText(refusal or tr(usual))
            for button in buttons.values():
                button.setEnabled(refusal is None)

    @staticmethod
    def _show_kinds(row, kinds, text, choose):
        while entry := row.takeAt(0):
            entry.widget().hide()
            entry.widget().deleteLater()
        buttons = {}
        for species in kinds:
            card = SpeciesCard(species, 96, text)
            card.button.clicked.connect(lambda _=False, chosen=species: choose(chosen))
            buttons[species.id] = card.button
            row.addWidget(card)
        return buttons

    def _change(self, species):
        # Пока окно с вопросом открыто, фокус-сессию могли начать из трея.
        price = self._game.change_price
        if self._refusal(price) is None and self._confirm(self._game.main, species):
            if self._refusal(price) is None:
                self._game.change_species(species)
        self.refresh()

    def _choose_second(self, species):
        price, old = self._second_price, self._game.second
        if self._refusal(price) is None and (old is None or self._confirm(old, species)):
            if self._refusal(price) is None:
                self._game.choose_second(species)
        self.refresh()

    def _confirm(self, old, species):
        price, coins = self._game.change_price, self._game.coins()
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle(tr("species.confirm_title"))
        dialog.setText(tr("species.confirm", whom=old.word("whom"), new=species.word("whom")))
        dialog.setInformativeText(
            tr("species.confirm_hint", price=format_coins(round(price)),
               left=format_coins(int(coins - price)))
        )
        change = dialog.addButton(tr("species.confirm_button"), QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton(tr("button.cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is change

    # --- вещи -------------------------------------------------------------

    def _rebuild(self, owned):
        for grid in (self._own_grid, self._shop_grid):
            while entry := grid.takeAt(0):
                entry.widget().hide()
                entry.widget().deleteLater()
        self.buttons = {}
        self.empty_label.setVisible(not any(item.id in owned for item in self._game.items))
        counts = {self._own_grid: 0, self._shop_grid: 0}
        for item in self._game.items:
            grid = self._own_grid if item.id in owned else self._shop_grid
            grid.addWidget(self._card(item, item.id in owned), *divmod(counts[grid], COLUMNS))
            counts[grid] += 1

    def _card(self, item, mine):
        card = QWidget()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(0, 0, 0, 0)
        icon = give_role(QLabel(alignment=Qt.AlignmentFlag.AlignCenter), "plate")
        icon.setFixedSize(PLATE, PLATE)
        icon.setPixmap(item_icon(item.id, ICON_SIZE))
        title = QLabel(item.name, alignment=Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        kind = kind_name(item.kind)
        if item.rare or item.gift:
            kind = tr("inventory.rare_note" if item.rare else "inventory.gift_note", kind=kind)
        kind_label = hint_label(kind)
        kind_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        button = QPushButton()
        action = self._game.toggle if mine else self._game.buy
        button.clicked.connect(lambda _=False: action(item))
        layout.addWidget(icon, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(title)
        layout.addWidget(kind_label)
        layout.addStretch()  # кнопки одного ряда стоят на одной линии
        layout.addWidget(button)
        self.buttons[item.id] = button
        return card

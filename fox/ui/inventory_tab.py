"""Вкладка «Инвентарь»: свои вещи и магазин."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from fox.core.items import KIND_NAMES
from fox.core.species import change_refusal
from fox.core.text import format_coins
from fox.ui.species_cards import SpeciesCard
from fox.ui.sprites import item_icon
from fox.ui.trip_box import SouvenirBox

COLUMNS = 4
ICON_SIZE = 64


class InventoryTab(QScrollArea):
    def __init__(self, game, focus=None, trips=None):
        super().__init__()
        self._game = game
        self._focus = focus
        self._trips = trips
        self._shown_species = None
        self.species_buttons = {}  # id вида -> кнопка
        self._shown_owned = None
        self.buttons = {}  # id вещи -> кнопка

        content = QWidget()
        layout = QVBoxLayout(content)
        self.coins_label = QLabel()
        font = self.coins_label.font()
        font.setPointSize(round(font.pointSize() * 1.4))
        font.setBold(True)
        self.coins_label.setFont(font)
        layout.addWidget(self.coins_label)
        hint = QLabel("Монеты дают за полезное время, квесты, новые уровни, достижения, боссов и походы.")
        hint.setEnabled(False)
        layout.addWidget(hint)

        self.empty_label = QLabel("Пока пусто. Загляните в магазин.")
        self._own_grid = self._add_box(layout, "Мои вещи", self.empty_label)
        if trips:
            self.souvenir_box = SouvenirBox(trips)
            layout.addWidget(self.souvenir_box)
        self._shop_grid = self._add_box(layout, "Магазин")
        self.species_box = QGroupBox("Сменить питомца")
        species_layout = QVBoxLayout(self.species_box)
        self.species_hint = QLabel()
        self.species_hint.setWordWrap(True)
        species_layout.addWidget(self.species_hint)
        self._species_row = QHBoxLayout()
        species_layout.addLayout(self._species_row)
        self.species_box.setVisible(len(game.kinds) > 1)
        layout.addWidget(self.species_box)
        layout.addStretch()
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        game.changed.connect(self.refresh)
        if focus:
            focus.active_changed.connect(lambda _: self.refresh())
        if trips:
            trips.departed.connect(self.refresh)
            trips.returned.connect(self.refresh)

    @staticmethod
    def _add_box(layout, title, *extra):
        box = QGroupBox(title)
        box_layout = QVBoxLayout(box)
        for widget in extra:
            box_layout.addWidget(widget)
        grid = QGridLayout()
        for column in range(COLUMNS):
            grid.setColumnStretch(column, 1)
        box_layout.addLayout(grid)
        layout.addWidget(box)
        return grid

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        coins, owned = self._game.coins(), self._game.owned()
        self.coins_label.setText(format_coins(coins))
        if len(self._game.kinds) > 1:
            self._refresh_species()
        if set(owned) != self._shown_owned:
            self._shown_owned = set(owned)
            self._rebuild(owned)
        for item in self._game.items:
            button = self.buttons[item.id]
            if item.id in owned:
                button.setText("Убрать" if owned[item.id] else "Использовать")
            elif item.gift:
                button.setText("Подарок к праздникам")
                button.setEnabled(False)
            elif item.rare:
                button.setText("За победу над боссом")
                button.setEnabled(False)
            else:
                button.setText(f"Купить за {item.price:g}")
                button.setEnabled(coins >= item.price)

    # --- смена питомца ----------------------------------------------------

    def _refusal(self):
        focusing = self._focus is not None and self._focus.active
        away = self._trips is not None and self._trips.away
        return change_refusal(self._game.change_price, self._game.coins(), focusing, away)

    def _refresh_species(self):
        if self._game.species is not self._shown_species:
            self._shown_species = self._game.species
            while entry := self._species_row.takeAt(0):
                entry.widget().hide()
                entry.widget().deleteLater()
            self.species_buttons = {}
            for species in self._game.kinds:
                if species is self._game.species:
                    continue
                card = SpeciesCard(species, 96, f"Сменить за {self._game.change_price:g}")
                card.button.clicked.connect(lambda _=False, chosen=species: self._change(chosen))
                self.species_buttons[species.id] = card.button
                self._species_row.addWidget(card)
        refusal = self._refusal()
        self.species_hint.setText(refusal or "Уровни, вещи и весь остальной прогресс сохранятся.")
        for button in self.species_buttons.values():
            button.setEnabled(refusal is None)

    def _change(self, species):
        # Пока окно с вопросом открыто, фокус-сессию могли начать из трея.
        if self._refusal() is None and self._confirm(species) and self._refusal() is None:
            self._game.change_species(species)
        self.refresh()

    def _confirm(self, species):
        price, coins = self._game.change_price, self._game.coins()
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Question)
        dialog.setWindowTitle("Смена питомца")
        dialog.setText(f"Сменить {self._game.species.names['whom']} на {species.names['whom']}?")
        dialog.setInformativeText(
            f"Цена: {format_coins(round(price))}. Останется: {format_coins(int(coins - price))}.\n"
            "Уровни, навыки, вещи, достижения и серия сохранятся. "
            "Вернуть прежнего питомца можно за ту же цену."
        )
        change = dialog.addButton("Сменить", QMessageBox.ButtonRole.AcceptRole)
        cancel = dialog.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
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
        card = QFrame()
        card.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(card)
        icon = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        icon.setFixedHeight(ICON_SIZE)
        icon.setPixmap(item_icon(item.id, ICON_SIZE))
        title = QLabel(item.title, alignment=Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        note = ", редкая вещь" if item.rare else ", подарок" if item.gift else ""
        kind = KIND_NAMES[item.kind] + note
        kind_label = QLabel(kind, alignment=Qt.AlignmentFlag.AlignCenter)
        kind_label.setEnabled(False)
        button = QPushButton()
        action = self._game.toggle if mine else self._game.buy
        button.clicked.connect(lambda _=False: action(item))
        for widget in (icon, title, kind_label, button):
            layout.addWidget(widget)
        self.buttons[item.id] = button
        return card

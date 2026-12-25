"""Вкладка «Инвентарь»: свои вещи и магазин."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QGroupBox, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from fox.core.items import KIND_NAMES
from fox.core.text import format_coins
from fox.ui.sprites import item_icon

COLUMNS = 4
ICON_SIZE = 64


class InventoryTab(QScrollArea):
    def __init__(self, game):
        super().__init__()
        self._game = game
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
        hint = QLabel("Монеты дают за полезное время, квесты, новые уровни, достижения и боссов.")
        hint.setEnabled(False)
        layout.addWidget(hint)

        self.empty_label = QLabel("Пока пусто. Загляните в магазин.")
        self._own_grid = self._add_box(layout, "Мои вещи", self.empty_label)
        self._shop_grid = self._add_box(layout, "Магазин")
        layout.addStretch()
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        game.changed.connect(self.refresh)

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

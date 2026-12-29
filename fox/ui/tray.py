"""Значок в трее и его меню."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from fox.core.text import format_clock, format_coins, format_duration
from fox.core.trips import LENGTH_NAMES, Length, left_text
from fox.ui.sprites import portrait


class Tray(QSystemTrayIcon):
    open_requested = Signal()
    focus_toggled = Signal()
    trip_requested = Signal(object)  # Length
    recall_requested = Signal()
    pause_toggled = Signal(bool)
    hide_toggled = Signal(bool)
    update_requested = Signal()
    quit_requested = Signal()

    def __init__(self, species, parent=None):
        super().__init__(parent)
        self.menu = QMenu()
        self.open_action = self.menu.addAction("Открыть окно")
        self.open_action.triggered.connect(lambda: self.open_requested.emit())
        self.focus_action = self.menu.addAction("Начать фокус-сессию")
        self.focus_action.triggered.connect(lambda: self.focus_toggled.emit())
        self.trip_menu = self.menu.addMenu("Отправить в поход")
        self.trip_actions = {}  # Length -> пункт меню
        for length in Length:
            action = self.trip_menu.addAction(LENGTH_NAMES[length])
            action.triggered.connect(lambda _=False, chosen=length: self.trip_requested.emit(chosen))
            self.trip_actions[length] = action
        self.recall_action = self.menu.addAction("Позвать домой…")
        self.recall_action.triggered.connect(lambda: self.recall_requested.emit())
        self.recall_action.setVisible(False)
        self.pause_action = self.menu.addAction("Пауза учёта")
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self.pause_toggled)
        self.hide_action = self.menu.addAction("Скрыть питомца")
        self.hide_action.setCheckable(True)
        self.hide_action.toggled.connect(self.hide_toggled)
        self.menu.addSeparator()
        self.update_action = self.menu.addAction("Обновление…")
        self.update_action.triggered.connect(lambda: self.update_requested.emit())
        self.quit_action = self.menu.addAction("Выход")
        self.quit_action.triggered.connect(lambda: self.quit_requested.emit())
        self.setContextMenu(self.menu)
        self._focus_tip = self._trip_tip = ""
        self.show_species(species)

    def show_species(self, species):
        self._title = species.title
        self.setIcon(QIcon(portrait(species.body, 64)))
        self._refresh_tip()

    def show_paused(self, paused):
        self.pause_action.setChecked(paused)
        self._refresh_tip()

    def show_focus(self, focus):
        left = format_clock(focus.seconds_left)
        self.focus_action.setText(
            f"Остановить сессию (осталось {left})" if focus.active
            else f"Начать фокус-сессию ({left})"
        )
        self.focus_action.setEnabled(focus.active or focus.can_start)
        stands = ", таймер стоит" if focus.waiting else ""
        self._focus_tip = f" — до перерыва {left}{stands}" if focus.active else ""
        self._refresh_tip()

    def show_trip(self, trips):
        for length, action in self.trip_actions.items():
            rule = trips.rules[length]
            action.setText(
                f"{LENGTH_NAMES[length]}: {format_duration(rule.minutes * 60)}, "
                f"{format_coins(round(rule.coins))}"
            )
        self.trip_menu.menuAction().setVisible(trips.enabled and not trips.away)
        self.recall_action.setVisible(trips.away)
        left = left_text(trips.trip.left) if trips.away else ""
        self.recall_action.setText(f"Позвать домой (до конца похода {left})…")
        self._trip_tip = f" — в походе, осталось {left}" if trips.away else ""
        self._refresh_tip()

    def _refresh_tip(self):
        paused = " — учёт на паузе" if self.pause_action.isChecked() else ""
        self.setToolTip(f"{self._title}{self._trip_tip}{self._focus_tip}{paused}")

"""Значок в трее и его меню."""

from PySide6.QtCore import Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from fox.core.i18n import tr
from fox.core.text import format_clock
from fox.core.trips import Length, left_text
from fox.game_service import MAIN, SECOND
from fox.ui.sprites import portrait
from fox.ui.trip_box import choice_text


class Tray(QSystemTrayIcon):
    open_requested = Signal()
    focus_toggled = Signal()
    trip_requested = Signal(object)  # Length
    recall_requested = Signal()
    pause_toggled = Signal(bool)
    week_requested = Signal()
    hide_toggled = Signal(bool)
    pet_toggled = Signal(str, bool)  # MAIN или SECOND, показать ли его
    update_requested = Signal()
    quit_requested = Signal()

    def __init__(self, species, parent=None):
        super().__init__(parent)
        self.menu = QMenu()
        self.open_action = self.menu.addAction("")
        self.open_action.triggered.connect(lambda: self.open_requested.emit())
        self.week_action = self.menu.addAction("")
        self.week_action.triggered.connect(lambda: self.week_requested.emit())
        self.focus_action = self.menu.addAction("")
        self.focus_action.triggered.connect(lambda: self.focus_toggled.emit())
        self.trip_menu = self.menu.addMenu("")
        self.trip_actions = {}  # Length -> пункт меню
        for length in Length:
            action = self.trip_menu.addAction("")
            action.triggered.connect(lambda _=False, chosen=length: self.trip_requested.emit(chosen))
            self.trip_actions[length] = action
        self.recall_action = self.menu.addAction("")
        self.recall_action.triggered.connect(lambda: self.recall_requested.emit())
        self.recall_action.setVisible(False)
        self.pause_action = self.menu.addAction("")
        self.pause_action.setCheckable(True)
        self.pause_action.toggled.connect(self.pause_toggled)
        self.pet_actions = {}  # MAIN и SECOND -> пункт меню, пока питомцев двое
        for role in (MAIN, SECOND):
            action = self.menu.addAction("")
            action.setCheckable(True)
            action.setVisible(False)
            action.triggered.connect(lambda on, chosen=role: self.pet_toggled.emit(chosen, on))
            self.pet_actions[role] = action
        self.hide_action = self.menu.addAction("")
        self.hide_action.setCheckable(True)
        self.hide_action.toggled.connect(self.hide_toggled)
        self.menu.addSeparator()
        self.update_action = self.menu.addAction("")
        self.update_action.triggered.connect(lambda: self.update_requested.emit())
        self.quit_action = self.menu.addAction("")
        self.quit_action.triggered.connect(lambda: self.quit_requested.emit())
        self.setContextMenu(self.menu)
        self._focus_tip = self._trip_tip = ""
        self.show_texts()
        self.show_species(species)

    def show_texts(self):
        """Надписи на языке программы. Остальные придут с show_focus и show_trip."""
        self.open_action.setText(tr("tray.open"))
        self.week_action.setText(tr("week.title"))
        self.trip_menu.setTitle(tr("tray.trip"))
        self.pause_action.setText(tr("tray.pause"))
        self.update_action.setText(tr("tray.update"))
        self.quit_action.setText(tr("tray.quit"))

    def show_species(self, species):
        self._title = species.title
        self.setIcon(QIcon(portrait(species.body, 64)))
        self._refresh_tip()

    def show_pair(self, game):
        """Кого из двоих видно. Последнего видимого скрывает только общий пункт."""
        for role, action in self.pet_actions.items():
            kind = game.main if role == MAIN else game.second
            action.setVisible(game.second is not None)
            if kind is not None:
                action.setText(tr("pair.on_screen", title=kind.title))
            action.setChecked(game.hidden != role)
            action.setEnabled(game.hidden in (None, role))
        self.hide_action.setText(tr("tray.hide_all" if game.second else "tray.hide"))

    def show_paused(self, paused):
        self.pause_action.setChecked(paused)
        self._refresh_tip()

    def show_focus(self, focus):
        left = format_clock(focus.seconds_left)
        self.focus_action.setText(
            tr("tray.focus_stop" if focus.active else "tray.focus_start", left=left)
        )
        self.focus_action.setEnabled(focus.active or focus.can_start)
        stands = tr("tray.tip_waiting") if focus.waiting else ""
        self._focus_tip = tr("tray.tip_focus", left=left) + stands if focus.active else ""
        self._refresh_tip()

    def show_trip(self, trips):
        for length, action in self.trip_actions.items():
            action.setText(choice_text(length, trips.rules[length]))
        self.trip_menu.menuAction().setVisible(trips.enabled and not trips.away)
        self.recall_action.setVisible(trips.away)
        left = left_text(trips.trip.left) if trips.away else ""
        self.recall_action.setText(tr("tray.recall", left=left))
        self._trip_tip = tr("tray.tip_trip", left=left) if trips.away else ""
        self._refresh_tip()

    def _refresh_tip(self):
        paused = tr("tray.tip_paused") if self.pause_action.isChecked() else ""
        self.setToolTip(f"{self._title}{self._trip_tip}{self._focus_tip}{paused}")

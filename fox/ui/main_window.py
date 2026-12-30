"""Главное окно с вкладками. Закрытие только прячет его."""

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import QTabWidget

from fox.core.i18n import tr
from fox.ui.hero_tab import HeroTab
from fox.ui.inventory_tab import InventoryTab
from fox.ui.quests_tab import QuestsTab
from fox.ui.settings_tab import SettingsTab
from fox.ui.statistics_tab import StatisticsTab


TITLE_HEIGHT = 32


class MainWindow(QTabWidget):
    update_requested = Signal()
    language_chosen = Signal(str)
    style_chosen = Signal(str)
    week_requested = Signal()

    def __init__(self, service, quests, game, rewards, reminders, focus, trips, balance, icon,
                 daily, open_chests, cast):
        super().__init__()
        self._parts = (
            service, quests, game, rewards, reminders, focus, trips, balance, daily, open_chests, cast,
        )
        self.setWindowTitle(game.species.title)
        self.setWindowIcon(icon)
        self.tabBar().setDrawBase(False)
        self.tabBar().setExpanding(False)
        room = self.screen().availableSize()  # на небольшом экране с масштабом 150 % оно выше
        self.resize(min(760, room.width()), min(680, room.height() - TITLE_HEIGHT))
        self._build()

    def _build(self):
        (service, quests, game, rewards, reminders, focus, trips, balance, daily,
         open_chests, cast) = self._parts
        self.hero_tab = HeroTab(
            service, game, balance, focus, trips, quests, daily, open_chests, cast
        )
        self.quests_tab = QuestsTab(service, quests, game, rewards, daily)
        self.inventory_tab = InventoryTab(game, focus, trips)
        self.statistics_tab = StatisticsTab(service)
        self.settings_tab = SettingsTab(service, reminders, game)
        self.settings_tab.second_requested.connect(self._choose_second)
        self.statistics_tab.week_requested.connect(self.week_requested)
        self.settings_tab.update_requested.connect(self.update_requested)
        self.settings_tab.language_chosen.connect(self.language_chosen)
        self.settings_tab.style_chosen.connect(self.style_chosen)
        self.addTab(self.hero_tab, tr("window.hero"))
        self.addTab(self.quests_tab, tr("window.quests"))
        self.addTab(self.inventory_tab, tr("window.inventory"))
        self.addTab(self.statistics_tab, tr("window.statistics"))
        self.addTab(self.settings_tab, tr("window.settings"))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and not self.isMinimized():
            self.hero_tab.scene.wake()

    def _choose_second(self):
        self.setCurrentWidget(self.inventory_tab)
        self.inventory_tab.show_second()

    def translate(self):
        """Собирает вкладки заново на новом языке. Окно остаётся на месте и на той же вкладке."""
        index = self.currentIndex()
        self.setUpdatesEnabled(False)
        while old := self.widget(0):
            self.removeTab(0)
            old.setParent(None)
            old.deleteLater()
        self._build()
        self.setCurrentIndex(index)
        self.setUpdatesEnabled(True)

    def open(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

"""Главное окно с вкладками. Закрытие только прячет его."""

from PySide6.QtWidgets import QTabWidget

from fox.ui.hero_tab import HeroTab
from fox.ui.inventory_tab import InventoryTab
from fox.ui.quests_tab import QuestsTab
from fox.ui.settings_tab import SettingsTab
from fox.ui.statistics_tab import StatisticsTab


class MainWindow(QTabWidget):
    def __init__(self, service, quests, game, rewards, reminders, focus, trips, balance, icon,
                 daily, open_chests):
        super().__init__()
        self.setWindowTitle(game.species.title)
        self.setWindowIcon(icon)
        self.resize(760, 680)
        self.hero_tab = HeroTab(
            service, game, balance, focus, trips, quests, daily, open_chests
        )
        self.quests_tab = QuestsTab(service, quests, game, rewards, daily)
        self.inventory_tab = InventoryTab(game, focus, trips)
        self.statistics_tab = StatisticsTab(service)
        self.settings_tab = SettingsTab(service, reminders)
        self.addTab(self.hero_tab, "Герой")
        self.addTab(self.quests_tab, "Квесты")
        self.addTab(self.inventory_tab, "Инвентарь")
        self.addTab(self.statistics_tab, "Статистика")
        self.addTab(self.settings_tab, "Настройки")

    def open(self):
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

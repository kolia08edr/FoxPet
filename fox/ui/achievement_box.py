"""Достижения на вкладке «Квесты»."""

from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel, QProgressBar

from fox.core.text import format_coins


class AchievementBox(QGroupBox):
    def __init__(self, rewards):
        super().__init__("Достижения")
        self._rewards = rewards
        self.bars = {}  # id достижения -> полоска
        grid = QGridLayout(self)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        for row, (item, _, _) in enumerate(rewards.states()):
            condition, bar = QLabel(item.condition), QProgressBar()
            reward = QLabel(f"+{format_coins(round(item.coins))}")
            for label in (condition, reward):
                label.setEnabled(False)
            bar.setRange(0, item.goal)
            for column, widget in enumerate((QLabel(item.title), condition, bar, reward)):
                grid.addWidget(widget, row, column)
            self.bars[item.id] = bar
        hint = QLabel(
            f"В счёт идут полные фокус-сессии от {rewards.focus_minutes:g} минут и перерывы, "
            "за которые выросло здоровье."
        )
        hint.setWordWrap(True)
        hint.setEnabled(False)
        grid.addWidget(hint, grid.rowCount(), 0, 1, 4)
        rewards.changed.connect(self.refresh)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        for item, earned, progress in self._rewards.states():
            bar = self.bars[item.id]
            bar.setValue(item.goal if earned else min(progress, item.goal))
            bar.setFormat("Получено ✓" if earned else f"{min(progress, item.goal)} / {item.goal}")

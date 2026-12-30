"""Достижения на вкладке «Квесты»."""

from PySide6.QtWidgets import QGridLayout, QLabel

from fox.core.i18n import number, tr
from fox.core.text import format_coins
from fox.ui.blocks import Bar, Card, hint_label, soften


class AchievementBox(Card):
    def __init__(self, rewards):
        super().__init__(tr("achievement.title"))
        self._rewards = rewards
        self.bars = {}  # id достижения -> полоска
        grid = QGridLayout()
        self.body.addLayout(grid)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(2, 1)
        for row, (item, _, _) in enumerate(rewards.states()):
            condition, bar = hint_label(item.condition), Bar()
            reward = soften(QLabel(f"+{format_coins(round(item.coins))}"))
            bar.setRange(0, item.goal)
            for column, widget in enumerate((QLabel(item.name), condition, bar, reward)):
                grid.addWidget(widget, row, column)
            self.bars[item.id] = bar
        self.body.addWidget(
            hint_label(tr("achievement.hint", minutes=number(rewards.focus_minutes)))
        )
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
            bar.setFormat(tr("achievement.earned") if earned else f"{min(progress, item.goal)} / {item.goal}")

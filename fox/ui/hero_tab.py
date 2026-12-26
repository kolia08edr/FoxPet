"""Вкладка «Герой»: питомец, общий уровень и навыки."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget,
)

from fox.core.categories import CATEGORY_NAMES
from fox.core.skills import SKILL_NAMES, Skill
from fox.core.text import format_coins
from fox.ui.focus_box import FocusBox
from fox.ui.sprites import load_animations

PORTRAIT_SIZE = 160


def skill_hints(balance):
    """Что нужно делать, чтобы навык рос."""
    hints = {skill: [] for skill in Skill}
    for category, gain in balance.gains.items():
        hints[gain.skill].append(f"{CATEGORY_NAMES[category]}: {gain.per_hour:g} опыта за час")
    rule = balance.breaks
    hints[Skill.HEALTH].append(
        f"Перерыв от {rule.min_minutes:g} до {rule.max_minutes:g} минут после "
        f"{rule.after_work_minutes:g} минут за ПК: {rule.experience:g} опыта"
    )
    return {skill: "\n".join(lines) for skill, lines in hints.items()}


class ExperienceBar(QProgressBar):
    def show_level(self, level):
        self.setRange(0, round(level.needed))
        self.setValue(int(level.current))
        self.setFormat(f"{int(level.current)} / {round(level.needed)}")


class HeroTab(QWidget):
    def __init__(self, service, game, balance, focus):
        super().__init__()
        self._service = service
        self._game = game
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.portrait = QLabel()
        self._show_look(game.look)
        game.look_changed.connect(self._show_look)
        top.addWidget(self.portrait)
        summary = QVBoxLayout()
        summary.addStretch()
        self.level_label = QLabel()
        font = self.level_label.font()
        font.setPointSize(font.pointSize() * 2)
        font.setBold(True)
        self.level_label.setFont(font)
        self.level_bar = ExperienceBar()
        self.total_label = QLabel()
        for widget in (self.level_label, self.level_bar, self.total_label):
            summary.addWidget(widget)
        summary.addStretch()
        top.addLayout(summary, stretch=1)
        layout.addLayout(top)

        self.focus_box = FocusBox(focus, lambda: game.species.title)
        game.species_changed.connect(lambda _: self.focus_box.refresh())
        layout.addWidget(self.focus_box)

        box = QGroupBox("Навыки")
        grid = QGridLayout(box)
        grid.setColumnStretch(2, 1)
        grid.setHorizontalSpacing(16)
        self.skill_rows = {}
        hints = skill_hints(balance)
        for index, skill in enumerate(Skill):
            level, bar, hint = QLabel(), ExperienceBar(), QLabel(hints[skill])
            hint.setEnabled(False)  # приглушённый цвет
            grid.addWidget(QLabel(SKILL_NAMES[skill]), index * 2, 0)
            grid.addWidget(level, index * 2, 1)
            grid.addWidget(bar, index * 2, 2)
            grid.addWidget(hint, index * 2 + 1, 2, alignment=Qt.AlignmentFlag.AlignTop)
            grid.setRowMinimumHeight(index * 2 + 1, 28)
            self.skill_rows[skill] = (level, bar)
        layout.addWidget(box)
        layout.addStretch()
        service.observed.connect(self.refresh)
        game.changed.connect(self.refresh)

    def _show_look(self, look):
        self.portrait.setPixmap(load_animations(PORTRAIT_SIZE, look)["stand"].right[0])

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        hero = self._service.current_hero()
        self.level_label.setText(f"Уровень {hero.level.number}")
        self.level_bar.show_level(hero.level)
        main = SKILL_NAMES[hero.main_skill].lower() if hero.main_skill else "пока не определился"
        self.total_label.setText(
            f"Всего опыта: {int(hero.total)}. Главный навык: {main}. "
            f"{format_coins(self._game.coins())}"
        )
        for skill, (label, bar) in self.skill_rows.items():
            level = hero.skill_level(skill)
            label.setText(f"ур. {level.number}")
            bar.show_level(level)

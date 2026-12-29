"""Вкладка «Герой»: питомец, общий уровень и навыки."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGridLayout, QGroupBox, QHBoxLayout, QLabel, QProgressBar, QVBoxLayout, QWidget,
)

from fox.core.categories import CATEGORY_NAMES
from fox.core.income import factor_text, income_text
from fox.core.skills import SKILL_NAMES, Skill
from fox.core.text import format_coins, format_days
from fox.ui.chest_box import ChestBox
from fox.ui.focus_box import FocusBox
from fox.ui.sprites import load_animations
from fox.ui.trip_box import TripBox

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
    def __init__(self, service, game, balance, focus, trips, quests, daily, open_chests):
        super().__init__()
        self._quests = quests
        self._service = service
        self._game = game
        self._trips = trips
        self._pose = None
        layout = QVBoxLayout(self)

        top = QHBoxLayout()
        self.portrait = QLabel()
        self._show_look()
        game.look_changed.connect(self._show_look)
        trips.changed.connect(self._show_pose)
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
        self.bonus_label = QLabel()
        self.income_label = QLabel()
        self.income_label.setWordWrap(True)
        self.bonus_label.setToolTip("Множитель действует на полезное время, сундук, фокус и квесты.")
        for widget in (
            self.level_label, self.level_bar, self.total_label, self.bonus_label, self.income_label,
        ):
            summary.addWidget(widget)
        summary.addStretch()
        top.addLayout(summary, stretch=1)
        layout.addLayout(top)

        self.focus_box = FocusBox(focus, lambda: game.species.title, lambda: trips.away)
        trips.changed.connect(self.focus_box.refresh)
        game.species_changed.connect(lambda _: self.focus_box.refresh())
        self.chest_box = ChestBox(daily, open_chests)
        layout.addWidget(self.chest_box)
        layout.addWidget(self.focus_box)
        self.trip_box = TripBox(trips, game)
        layout.addWidget(self.trip_box)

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

    def _show_look(self, *_):
        """В походе он нарисован с рюкзачком."""
        self._pose = "hike" if self._trips.away else "stand"
        animations = load_animations(PORTRAIT_SIZE, self._game.look)
        self.portrait.setPixmap(animations[self._pose].right[0])

    def _show_pose(self):
        if (self._pose == "hike") != self._trips.away:
            self._show_look()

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
        streak, factor = self._quests.current_streak(), self._quests.factor()
        self.bonus_label.setVisible(self._quests.has_bonus)
        self.bonus_label.setText(
            f"Серия {format_days(streak)}: монет больше в {factor_text(factor)[1:]} раза" if factor > 1
            else f"За {self._quests.streak_minutes:g} минут пользы начнётся серия, и монет станет больше"
        )
        self.income_label.setText(income_text(self._game.income()))
        self.focus_box.refresh()
        for skill, (label, bar) in self.skill_rows.items():
            level = hero.skill_level(skill)
            label.setText(f"ур. {level.number}")
            bar.show_level(level)

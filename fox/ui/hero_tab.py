"""Вкладка «Герой»: питомец, общий уровень и навыки. Подробности — в подсказках."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from fox.core.categories import category_name
from fox.core.i18n import grouped, number, tr
from fox.core.income import factor_text, income_text
from fox.core.skills import Skill, skill_name
from fox.core.text import format_coins, format_days
from fox.ui.chest_box import ChestBox, chest_hint
from fox.ui.focus_box import FocusBox
from fox.ui.quiet import NAME_WIDTH, HintLabel, ThinBar, soften
from fox.ui.sprites import load_animations
from fox.ui.trip_box import TripBox

PORTRAIT_SIZE = 128
MARGIN, GAP, STEP = 32, 32, 14  # поля, между разделами, между строками раздела


def skill_hints(balance):
    """Что нужно делать, чтобы навык рос."""
    hints = {skill: [] for skill in Skill}
    for category, gain in balance.gains.items():
        hints[gain.skill].append(tr(
            "hero.category_hint", category=category_name(category), experience=number(gain.per_hour),
        ))
    rule = balance.breaks
    hints[Skill.HEALTH].append(tr(
        "hero.break_hint", least=number(rule.min_minutes), most=number(rule.max_minutes),
        work=number(rule.after_work_minutes), experience=number(rule.experience),
    ))
    return {skill: "\n".join(lines) for skill, lines in hints.items()}


def level_hint(level):
    return tr("hero.experience", current=grouped(int(level.current)), needed=grouped(round(level.needed)))


class HeroTab(QWidget):
    def __init__(self, service, game, balance, focus, trips, quests, daily, open_chests):
        super().__init__()
        self._quests = quests
        self._service = service
        self._game = game
        self._trips = trips
        self._daily = daily
        self._pose = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(GAP)
        layout.addLayout(self._build_top())

        affairs = QVBoxLayout()
        affairs.setSpacing(STEP)
        self.chest_box = ChestBox(daily, open_chests)
        self.focus_box = FocusBox(focus, self._title, lambda: trips.away)
        self.trip_box = TripBox(trips, game)
        for box in (self.chest_box, self.focus_box, self.trip_box):
            affairs.addWidget(box)
        layout.addLayout(affairs)
        layout.addLayout(self._build_skills(skill_hints(balance)))
        layout.addStretch()

        game.look_changed.connect(self._show_look)
        trips.changed.connect(self._trip_changed)
        game.species_changed.connect(self.focus_box.refresh)
        service.observed.connect(self.refresh)
        game.changed.connect(self.refresh)

    def _title(self):
        return self._game.species.title

    def _build_top(self):
        top = QHBoxLayout()
        top.setSpacing(24)
        self.portrait = QLabel()
        self._show_look()
        top.addWidget(self.portrait)
        self.level_label = HintLabel()
        font = self.level_label.font()
        font.setPointSize(font.pointSize() * 2)
        font.setBold(True)
        self.level_label.setFont(font)
        self.level_bar = ThinBar()
        self.coins_label, self.streak_label = HintLabel(), HintLabel()
        soften(self.streak_label)
        purse = QHBoxLayout()
        purse.setSpacing(24)
        purse.addWidget(self.coins_label)
        purse.addWidget(self.streak_label)
        purse.addStretch()
        summary = QVBoxLayout()
        summary.setSpacing(12)
        summary.addStretch()
        summary.addWidget(self.level_label, alignment=Qt.AlignmentFlag.AlignLeft)
        summary.addWidget(self.level_bar)
        summary.addLayout(purse)
        summary.addStretch()
        top.addLayout(summary, stretch=1)
        return top

    def _build_skills(self, hints):
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(STEP)
        grid.setColumnMinimumWidth(0, NAME_WIDTH)
        grid.setColumnStretch(2, 1)
        self._hints = hints
        self.skill_rows = {}
        for index, skill in enumerate(Skill):
            name, level, bar = HintLabel(), HintLabel(), ThinBar()
            name.setText(skill_name(skill))
            level.setAlignment(Qt.AlignmentFlag.AlignRight)
            soften(level)
            for column, widget in enumerate((name, level, bar)):
                grid.addWidget(widget, index, column)
            self.skill_rows[skill] = name, level, bar
        return grid

    def _show_look(self, *_):
        """В походе он нарисован с рюкзачком."""
        self._pose = "hike" if self._trips.away else "stand"
        ratio = self.devicePixelRatioF()
        picture = load_animations(round(PORTRAIT_SIZE * ratio), self._game.look)[self._pose].right[0]
        picture.setDevicePixelRatio(ratio)
        self.portrait.setPixmap(picture)

    def _trip_changed(self):
        if (self._pose == "hike") != self._trips.away:
            self._show_look()
        self.focus_box.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        hero = self._service.current_hero()
        main = skill_name(hero.main_skill).lower() if hero.main_skill else tr("hero.no_skill")
        self.level_label.setText(tr("hero.level", n=hero.level.number))
        self.level_bar.show_share(hero.level.current / hero.level.needed)
        total = tr("hero.total", total=grouped(int(hero.total)), skill=main)
        for widget in (self.level_label, self.level_bar):
            widget.setToolTip(f"{level_hint(hero.level)}\n{total}")
        self._show_coins()
        self.focus_box.refresh()
        for skill, (name, label, bar) in self.skill_rows.items():
            level = hero.skill_level(skill)
            label.setText(str(level.number))
            bar.show_share(level.current / level.needed)
            for widget in (name, label, bar):
                widget.setToolTip(f"{level_hint(level)}\n{self._hints[skill]}")

    def _show_coins(self):
        self.coins_label.setText(format_coins(self._game.coins()))
        lines = income_text(self._game.income()), chest_hint(self._daily)
        self.coins_label.setToolTip("\n".join(filter(None, lines)))
        quests = self._quests
        streak, factor = quests.current_streak(), quests.factor()
        text = tr("hero.streak", days=format_days(streak)) if streak else tr("hero.no_streak")
        if factor > 1:
            text += " · " + tr("hero.factor", factor=factor_text(factor))
        self.streak_label.setVisible(quests.has_bonus)
        self.streak_label.setText(text)
        hint = "hero.streak_hint" if streak else "hero.no_streak_hint"
        self.streak_label.setToolTip(tr(hint, minutes=number(quests.streak_minutes)))

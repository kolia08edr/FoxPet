"""Вкладка «Квесты»: серия дней, готовые и собственные квесты."""

from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from fox.core.i18n import number, tr
from fox.core.quests import Repeat, repeat_name
from fox.core.skills import Skill, skill_name
from fox.core.tasks import progress_text as task_text
from fox.core.text import format_coins, format_days, format_duration
from fox.ui.achievement_box import AchievementBox
from fox.ui.boss_box import BossBox


def progress_text(state):
    quest = state.quest
    if state.done:
        return tr("quests.done")
    if quest.breaks:
        return tr("goal.progress", ready=int(state.progress), needed=quest.breaks)
    return tr(
        "goal.progress", ready=format_duration(state.progress), needed=format_duration(quest.target)
    )


class QuestsTab(QScrollArea):
    def __init__(self, activity, quests, game, rewards, daily):
        super().__init__()
        self._daily = daily
        self._activity = activity
        self._quests = quests
        self._shown_ids = None
        self.rows = {}  # id квеста -> (полоска или None, кнопка «Готово» или None)

        content = QWidget()
        layout = QVBoxLayout(content)
        self.streak_label = QLabel()
        font = self.streak_label.font()
        font.setPointSize(round(font.pointSize() * 1.4))
        font.setBold(True)
        self.streak_label.setFont(font)
        self.streak_hint = QLabel()
        self.streak_hint.setEnabled(False)
        layout.addWidget(self.streak_label)
        layout.addWidget(self.streak_hint)

        self.task_box = QGroupBox(tr("quests.task"))
        task_grid = QGridLayout(self.task_box)
        self.task_label, self.task_reward = QLabel(), QLabel()
        self.task_label.setWordWrap(True)
        self.task_reward.setEnabled(False)
        self.task_bar = QProgressBar()
        self.task_bar.setRange(0, 100)
        self.task_progress = QLabel()
        self.task_progress.setEnabled(False)
        self.task_button = QPushButton(tr("quests.replace"))
        self.task_button.setToolTip(tr("quests.replace_hint"))
        self.task_button.clicked.connect(self._replace_task)
        task_grid.addWidget(self.task_label, 0, 0)
        task_grid.addWidget(self.task_reward, 0, 1)
        task_grid.addWidget(self.task_button, 0, 2)
        task_grid.addWidget(self.task_bar, 1, 0, 1, 3)
        task_grid.addWidget(self.task_progress, 2, 0, 1, 3)
        task_grid.setColumnStretch(0, 1)
        layout.addWidget(self.task_box)

        self._grids = {}
        for key in ("day", "week", "custom"):
            box = QGroupBox(tr(f"quests.{key}"))
            box_layout = QVBoxLayout(box)
            grid = QGridLayout()
            box_layout.addLayout(grid)
            if key == "custom":
                box_layout.addLayout(self._build_form())
                limit, coins = quests.custom_limits
                hint = QLabel(tr("quests.limits", number=number(limit), coins=number(coins)))
                hint.setEnabled(False)
                box_layout.addWidget(hint)
            self._grids[key] = grid
            layout.addWidget(box)
        self.boss_box = BossBox(game)
        layout.addWidget(self.boss_box)
        self.achievement_box = AchievementBox(rewards)
        layout.addWidget(self.achievement_box)
        layout.addStretch()
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)

        activity.observed.connect(self.refresh)
        quests.completed.connect(self.refresh)
        daily.changed.connect(self._show_task)

    def _build_form(self):
        row = QHBoxLayout()
        self.title_edit = QLineEdit(placeholderText=tr("quests.example"))
        self.title_edit.setMaxLength(80)
        self.title_edit.returnPressed.connect(self._add)
        self.repeat_box, self.skill_box = QComboBox(), QComboBox()
        for repeat in Repeat:
            self.repeat_box.addItem(repeat_name(repeat), repeat.value)
        for skill in Skill:
            if skill is not Skill.HEALTH:  # здоровье растёт только за перерывы
                self.skill_box.addItem(skill_name(skill), skill.value)
        self.add_button = QPushButton(tr("button.add"))
        self.add_button.clicked.connect(self._add)
        row.addWidget(self.title_edit, stretch=1)
        for widget in (self.repeat_box, self.skill_box, self.add_button):
            row.addWidget(widget)
        return row

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        self._activity.tracker.flush()
        streak = self._quests.current_streak()
        self.streak_label.setText(tr("quests.streak", days=format_days(streak)))
        self.streak_hint.setText(
            tr("quests.streak_hint", best=format_days(self._quests.streak.best),
               minutes=number(self._quests.streak_minutes))
        )
        self._show_task()
        self.achievement_box.refresh()
        states = self._quests.states()
        ids = [state.quest.id for state in states]
        if ids != self._shown_ids:  # строки пересоздаём, только когда меняется список
            self._shown_ids = ids
            self._rebuild(states)
        for state in states:
            bar, button = self.rows[state.quest.id]
            if bar:
                target = round(state.quest.target)
                bar.setRange(0, target)
                bar.setValue(target if state.done else min(int(state.progress), target))
                bar.setFormat(progress_text(state))
            else:
                button.setEnabled(not state.done)
                button.setText(tr("quests.done" if state.done else "button.done"))

    def _show_task(self):
        if not self.isVisible():
            return
        found = self._daily.task()
        self.task_box.setVisible(found is not None)
        if found is None:
            return
        task, facts, done, replaceable = found
        self.task_label.setText(task.name)
        self.task_reward.setText(f"+{format_coins(self._daily.task_coins)}")
        self.task_bar.setValue(100 if done else int(task.share(facts) * 100))
        self.task_bar.setFormat(tr("quests.done") if done else "%p%")
        self.task_progress.setVisible(not done)
        self.task_progress.setText(tr("quests.task_ready", progress=task_text(task, facts)))
        self.task_button.setVisible(replaceable)

    def _replace_task(self):
        self._daily.replace_task()

    def _rebuild(self, states):
        for grid in self._grids.values():
            while item := grid.takeAt(0):
                item.widget().hide()
                item.widget().deleteLater()
        self.rows = {}
        for state in states:
            quest = state.quest
            grid = self._grids["custom" if quest.manual else quest.repeat.value]
            row = grid.rowCount()
            title = QLabel(quest.name)
            title.setWordWrap(True)
            grid.addWidget(title, row, 0)
            reward = QLabel(f"+{quest.experience:g}, {skill_name(quest.skill).lower()}")
            reward.setEnabled(False)
            if quest.manual:
                grid.addWidget(QLabel(repeat_name(quest.repeat)), row, 1)
                done, remove = QPushButton(), QPushButton(tr("button.remove"))
                done.clicked.connect(lambda _=False, q=quest: self._quests.complete_manual(q))
                remove.clicked.connect(lambda _=False, q=quest: self._remove(q))
                grid.addWidget(reward, row, 2)
                grid.addWidget(done, row, 3)
                grid.addWidget(remove, row, 4)
                self.rows[quest.id] = None, done
            else:
                bar = QProgressBar()
                grid.addWidget(bar, row, 1)
                grid.addWidget(reward, row, 2)
                self.rows[quest.id] = bar, None
        for key, grid in self._grids.items():
            grid.setHorizontalSpacing(12)
            grid.setColumnStretch(0, 1)
            if key != "custom":
                grid.setColumnStretch(1, 1)
                grid.setColumnMinimumWidth(2, 130)

    def _add(self):
        title = self.title_edit.text().strip()
        if title:
            self._quests.add_custom(
                title, Repeat(self.repeat_box.currentData()), Skill(self.skill_box.currentData())
            )
            self.title_edit.clear()
            self.refresh()

    def _remove(self, quest):
        self._quests.remove_custom(quest)
        self.refresh()

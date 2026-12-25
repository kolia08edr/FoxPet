"""Боссы на вкладке «Квесты»."""

from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QPushButton, QSpinBox, QVBoxLayout,
)

from fox.core.categories import CATEGORY_NAMES, Category


class BossBox(QGroupBox):
    def __init__(self, game):
        super().__init__("Боссы")
        self._game = game
        self._shown = None
        self.bars = {}  # номер босса -> полоска здоровья
        self.remove_buttons = {}
        layout = QVBoxLayout(self)
        hint = QLabel(
            "Босс — большая цель, например экзамен. Каждый час в его категории наносит урон. "
            "Если боссов несколько, сначала бьётся верхний."
        )
        hint.setWordWrap(True)
        hint.setEnabled(False)
        layout.addWidget(hint)
        self._grid = QGridLayout()
        self._grid.setHorizontalSpacing(12)
        self._grid.setColumnStretch(0, 1)
        self._grid.setColumnStretch(2, 1)
        layout.addLayout(self._grid)
        layout.addLayout(self._build_form())
        game.changed.connect(self.refresh)

    def _build_form(self):
        row = QHBoxLayout()
        self.title_edit = QLineEdit(placeholderText="Новый босс, например: экзамен по физике")
        self.title_edit.setMaxLength(80)
        self.title_edit.returnPressed.connect(self._add)
        self.category_box = QComboBox()
        for category in self._game.boss_categories():
            self.category_box.addItem(CATEGORY_NAMES[category], category.value)
        self.hours_spin = QSpinBox(minimum=1, maximum=500, value=20, suffix=" ч")
        self.hours_spin.setToolTip("Сколько часов подготовки нужно для победы")
        self.add_button = QPushButton("Добавить")
        self.add_button.clicked.connect(self._add)
        row.addWidget(self.title_edit, stretch=1)
        for widget in (self.category_box, self.hours_spin, self.add_button):
            row.addWidget(widget)
        return row

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        if not self.isVisible():
            return
        bosses = self._game.bosses()
        shown = [(boss.id, boss.defeated) for boss in bosses]
        if shown != self._shown:
            self._shown = shown
            self._rebuild(bosses)
        for boss in bosses:
            bar = self.bars[boss.id]
            bar.setRange(0, round(boss.health))
            bar.setValue(round(boss.left))
            if boss.defeated:
                reward = self._game.item_title(boss.reward)
                bar.setFormat("Побеждён ✓" + (f" Награда: {reward}" if reward else ""))
            else:
                hours = self._game.hours(boss.left)
                bar.setFormat(
                    f"{round(boss.left)} / {round(boss.health)} (ещё {hours:.1f} ч)".replace(".", ",")
                )

    def _rebuild(self, bosses):
        while entry := self._grid.takeAt(0):
            entry.widget().hide()
            entry.widget().deleteLater()
        self.bars, self.remove_buttons = {}, {}
        for row, boss in enumerate(bosses):
            title = QLabel(boss.title)
            title.setWordWrap(True)
            bar, remove = QProgressBar(), QPushButton("Удалить")
            remove.clicked.connect(lambda _=False, b=boss: self._remove(b))
            for column, widget in enumerate(
                (title, QLabel(CATEGORY_NAMES[boss.category]), bar, remove)
            ):
                self._grid.addWidget(widget, row, column)
            self.bars[boss.id], self.remove_buttons[boss.id] = bar, remove

    def _add(self):
        title = self.title_edit.text().strip()
        if title:
            self._game.add_boss(
                title, Category(self.category_box.currentData()), self.hours_spin.value()
            )
            self.title_edit.clear()

    def _remove(self, boss):
        if boss.defeated or self._confirm(boss):
            self._game.remove_boss(boss)

    def _confirm(self, boss):
        dialog = QMessageBox(self)
        dialog.setWindowTitle("Удаление босса")
        dialog.setText(f"Удалить босса «{boss.title}»?")
        dialog.setInformativeText("Нанесённый урон пропадёт, награды не будет.")
        delete = dialog.addButton("Удалить", QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is delete

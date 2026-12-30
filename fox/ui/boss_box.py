"""Боссы на вкладке «Квесты»."""

from PySide6.QtWidgets import (
    QComboBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressBar,
    QPushButton, QSpinBox, QVBoxLayout,
)

from fox.core.categories import Category, category_name
from fox.core.i18n import number, tr


class BossBox(QGroupBox):
    def __init__(self, game):
        super().__init__(tr("boss.title"))
        self._game = game
        self._shown = None
        self.bars = {}  # номер босса -> полоска здоровья
        self.remove_buttons = {}
        layout = QVBoxLayout(self)
        hint = QLabel(
            tr("boss.hint")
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
        self.title_edit = QLineEdit(placeholderText=tr("boss.example"))
        self.title_edit.setMaxLength(80)
        self.title_edit.returnPressed.connect(self._add)
        self.category_box = QComboBox()
        for category in self._game.boss_categories():
            self.category_box.addItem(category_name(category), category.value)
        self.hours_spin = QSpinBox(minimum=1, maximum=500, value=20, suffix=tr("boss.hours"))
        self.hours_spin.setToolTip(tr("boss.hours_hint"))
        self.add_button = QPushButton(tr("button.add"))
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
                bar.setFormat(tr("boss.defeated") + (f" {tr('boss.reward', title=reward)}" if reward else ""))
            else:
                hours = self._game.hours(boss.left)
                bar.setFormat(
                    tr("boss.health", left=round(boss.left), health=round(boss.health),
                       hours=number(hours, 1))
                )

    def _rebuild(self, bosses):
        while entry := self._grid.takeAt(0):
            entry.widget().hide()
            entry.widget().deleteLater()
        self.bars, self.remove_buttons = {}, {}
        for row, boss in enumerate(bosses):
            title = QLabel(boss.title)
            title.setWordWrap(True)
            bar, remove = QProgressBar(), QPushButton(tr("button.remove"))
            remove.clicked.connect(lambda _=False, b=boss: self._remove(b))
            for column, widget in enumerate(
                (title, QLabel(category_name(boss.category)), bar, remove)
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
        dialog.setWindowTitle(tr("boss.remove_title"))
        dialog.setText(tr("boss.remove", title=boss.title))
        dialog.setInformativeText(tr("boss.remove_hint"))
        delete = dialog.addButton(tr("button.remove"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton(tr("button.cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is delete

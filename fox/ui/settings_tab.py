"""Вкладка «Настройки»: учёт времени, правила категорий, исключения, история."""

from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
)

from fox.core.categories import (
    Category, IdleLimits, IdleMode, Rule, category_name, idle_mode_name, normalize_program,
)
from fox.core.character import FREQUENCIES, frequency_name
from fox.core.i18n import tr
from fox.core.reminders import Preferences
from fox.core.styles import STYLES
from fox.core.text import format_duration
from fox.core.tracker import Status
from fox.game_service import MAIN, SECOND
from fox.system import autostart
from fox.ui import theme
from fox.ui.blocks import Card, Check, Choice, Clock, Number, Page, hint_label
from fox.ui.language_box import LanguageBox
from fox.version import VERSION

PROGRAMS, WORDS, CATEGORY, IDLE = range(4)


def describe(observation, last_program=None):
    if observation.status is Status.PAUSED:
        return tr("settings.paused")
    if observation.status is Status.SKIPPED:
        if last_program is None:
            return tr("settings.skipped")
        # Обычно активно само окно лисёнка: показываем, что было до него.
        return tr("settings.last", program=last_program.program,
                  category=category_name(last_program.category))
    text = tr("settings.now", program=observation.program,
              category=category_name(observation.category))
    if observation.status is Status.IDLE:
        text += " " + tr("settings.idle")
    return text


class SettingsTab(Page):
    update_requested = Signal()
    language_chosen = Signal(str)
    style_chosen = Signal(str)
    second_requested = Signal()  # выбрать второго питомца

    def __init__(self, service, reminders, game=None):
        super().__init__()
        self._service = service
        self._reminders = reminders
        self._game = game
        self._loading = False
        layout = self.column
        layout.addWidget(self._build_tracking())
        layout.addWidget(self._build_reminders())
        if game and len(game.kinds) > 1:
            layout.addWidget(self._build_pets())
        layout.addWidget(self._build_program())
        layout.addWidget(self._build_rules(), stretch=1)
        layout.addWidget(self._build_exclusions())
        service.observed.connect(self.refresh_status)
        service.paused_changed.connect(self.pause_box.setChecked)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_status()

    # --- учёт -------------------------------------------------------------

    def _build_tracking(self):
        box = Card(tr("settings.tracking"))
        layout = box.body
        self.status_label = QLabel()
        self.today_label = QLabel()
        self.today_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addWidget(self.today_label)

        self.pause_box = Check(tr("settings.pause"))
        self.pause_box.setChecked(self._service.paused)
        self.pause_box.toggled.connect(self._service.set_paused)
        layout.addWidget(self.pause_box)

        layout.addWidget(QLabel(tr("settings.limit")))
        row = QHBoxLayout()
        limits = self._service.limits
        self.limit_spins = {}
        for mode in IdleMode:
            spin = Number(minimum=1, maximum=240, suffix=tr("settings.minutes"))
            spin.setValue(getattr(limits, mode.value))
            spin.valueChanged.connect(self._save_limits)
            self.limit_spins[mode] = spin
            row.addWidget(QLabel(idle_mode_name(mode).lower()))
            row.addWidget(spin)
            row.addSpacing(16)
        row.addStretch()
        layout.addLayout(row)

        self.clear_button = QPushButton(tr("settings.clear"))
        self.clear_button.clicked.connect(self._clear_history)
        layout.addWidget(self.clear_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def refresh_status(self, *_):
        if not self.isVisible():
            return
        self.status_label.setText(describe(self._service.last, self._service.last_program))
        totals = self._service.today_totals()
        parts = [
            tr("settings.today_row", name=category_name(c).lower(), time=format_duration(totals[c]))
            for c in Category if totals.get(c, 0) > 0
        ]
        self.today_label.setText(
            tr("settings.today", rows=", ".join(parts) or tr("settings.nothing"))
        )

    def _save_limits(self):
        values = {mode.value: spin.value() for mode, spin in self.limit_spins.items()}
        self._service.set_limits(IdleLimits(**values))

    def _clear_history(self):
        if self._confirm_clear():
            self._service.clear_history()
            self.refresh_status()

    def _confirm_clear(self):
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Icon.Warning)
        dialog.setWindowTitle(tr("settings.clear_title"))
        dialog.setText(tr("settings.clear_ask"))
        dialog.setInformativeText(tr("settings.clear_hint"))
        delete = dialog.addButton(tr("button.remove"), QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton(tr("button.cancel"), QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is delete

    # --- напоминания ------------------------------------------------------

    def _build_reminders(self):
        box = Card(tr("settings.reminders"))
        layout = box.body
        preferences = self._reminders.preferences

        self.break_box = Check(tr("settings.break"))
        self.break_box.setChecked(preferences.break_reminder)
        self.break_spin = Number(minimum=10, maximum=240, suffix=tr("settings.minutes"))
        self.break_spin.setValue(preferences.break_minutes)
        self.summary_box = Check(tr("settings.summary"))
        self.summary_box.setChecked(preferences.day_summary)
        self.summary_time = Clock(displayFormat="HH:mm")
        self.summary_time.setTime(QTime.fromString(preferences.summary_time, "HH:mm"))
        for check, value in ((self.break_box, self.break_spin), (self.summary_box, self.summary_time)):
            row = QHBoxLayout()
            row.addWidget(check)
            row.addWidget(value)
            row.addStretch()
            layout.addLayout(row)

        self.sound_box = Check(tr("settings.sounds"))
        self.sound_box.setChecked(preferences.sounds)
        layout.addWidget(self.sound_box)
        self.remarks_box = Check(tr("settings.remarks"))
        self.remarks_box.setChecked(preferences.remarks)
        self.frequency_box = Choice()
        for value in FREQUENCIES:
            self.frequency_box.addItem(frequency_name(value), value)
        known = self.frequency_box.findData(preferences.remark_frequency)
        self.frequency_box.setCurrentIndex(known if known >= 0 else self.frequency_box.findData("usual"))
        self.frequency_box.setEnabled(preferences.remarks)
        self.remarks_box.toggled.connect(self.frequency_box.setEnabled)
        row = QHBoxLayout()
        row.addWidget(self.remarks_box)
        row.addWidget(self.frequency_box)
        row.addStretch()
        layout.addLayout(row)
        self.autostart_box = Check(tr("settings.autostart"))
        self.autostart_box.setChecked(autostart.is_enabled())
        self.autostart_box.toggled.connect(self._set_autostart)
        layout.addWidget(self.autostart_box)

        for check in (self.break_box, self.summary_box, self.sound_box, self.remarks_box):
            check.toggled.connect(self._save_preferences)
        self.frequency_box.currentIndexChanged.connect(self._save_preferences)
        self.break_spin.valueChanged.connect(self._save_preferences)
        self.summary_time.timeChanged.connect(self._save_preferences)
        return box

    # --- питомцы ----------------------------------------------------------

    def _build_pets(self):
        box = Card(tr("pair.title"))
        row = QHBoxLayout()
        box.body.addLayout(row)
        self.pet_boxes = {}  # MAIN и SECOND -> галочка
        for role in (MAIN, SECOND):
            check = Check()
            check.clicked.connect(lambda on, chosen=role: self._show_pet(chosen, on))
            self.pet_boxes[role] = check
            row.addWidget(check)
        row.setSpacing(24)
        self.second_button = QPushButton(tr("pair.invite"))
        self.second_button.clicked.connect(lambda: self.second_requested.emit())
        row.addWidget(self.second_button)
        row.addStretch()
        self._game.pair_changed.connect(self.refresh_pets)
        self.refresh_pets()
        return box

    def _show_pet(self, role, shown):
        self._game.set_hidden(None if shown else role)

    def refresh_pets(self):
        game = self._game
        for role, check in self.pet_boxes.items():
            kind = game.main if role == MAIN else game.second
            check.setVisible(game.second is not None)
            if kind is not None:
                check.setText(tr("pair.on_screen", title=kind.title))
            check.setChecked(game.hidden != role)
            check.setEnabled(game.hidden in (None, role))  # хотя бы один остаётся
        self.second_button.setVisible(game.second is None)

    def _build_program(self):
        box = Card(tr("settings.program"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(3, 1)
        box.body.addLayout(grid)
        self.update_button = QPushButton(tr("settings.update"))
        self.update_button.clicked.connect(lambda: self.update_requested.emit())
        self.language_box = LanguageBox()
        self.language_box.chosen.connect(self.language_chosen)
        self.style_box = Choice()
        for name in STYLES:
            self.style_box.addItem(tr(f"style.{name}"), name)
        self.style_box.setCurrentIndex(self.style_box.findData(theme.style()))
        self.style_box.activated.connect(self._choose_style)
        for line, (name, widget) in enumerate((
            (tr("settings.style"), self.style_box),
            (tr("settings.language"), self.language_box),
            (tr("settings.version", version=VERSION), self.update_button),
        )):
            grid.addWidget(QLabel(name), line, 0)
            grid.addWidget(widget, line, 1)
        return box

    def _choose_style(self, index):
        name = self.style_box.itemData(index)
        if name != theme.style():
            self.style_chosen.emit(name)

    def _save_preferences(self, *_):
        self._reminders.set_preferences(Preferences(
            break_reminder=self.break_box.isChecked(),
            break_minutes=self.break_spin.value(),
            day_summary=self.summary_box.isChecked(),
            summary_time=self.summary_time.time().toString("HH:mm"),
            sounds=self.sound_box.isChecked(),
            remarks=self.remarks_box.isChecked(),
            remark_frequency=self.frequency_box.currentData(),
        ))

    def _set_autostart(self, enabled):
        try:
            autostart.set_enabled(enabled)
        except OSError as error:
            QMessageBox.warning(self, "FoxPet", tr("settings.autostart_failed", error=error))
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(not enabled)
            self.autostart_box.blockSignals(False)

    # --- правила ----------------------------------------------------------

    def _build_rules(self):
        box = Card(tr("settings.rules"))
        layout = box.body
        layout.addWidget(hint_label(tr("settings.rules_hint")))

        self.table = QTableWidget(0, 4)
        self.table.setMinimumHeight(220)
        self.table.setHorizontalHeaderLabels(
            [tr(f"settings.{name}") for name in ("programs", "words", "category", "threshold")]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(PROGRAMS, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(WORDS, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(CATEGORY, 120)
        self.table.setColumnWidth(IDLE, 120)
        self.table.itemChanged.connect(self._save_rules)
        layout.addWidget(self.table)

        row = QHBoxLayout()
        self.rule_buttons = {}
        for name, action in (
            ("add", self._add_rule), ("remove", self._remove_rule),
            ("up", lambda: self._move_rule(-1)), ("down", lambda: self._move_rule(1)),
        ):
            button = QPushButton(tr(f"button.{name}"))
            button.clicked.connect(lambda _=False, action=action: action())
            self.rule_buttons[name] = button
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        self._show_rules(self._service.rules)
        return box

    def _show_rules(self, rules, selected=None):
        self._loading = True
        self.table.setRowCount(0)
        for row, rule in enumerate(rules):
            self.table.insertRow(row)
            self.table.setItem(row, PROGRAMS, QTableWidgetItem(rule.programs))
            self.table.setItem(row, WORDS, QTableWidgetItem(rule.words))
            self.table.setCellWidget(row, CATEGORY, self._combo(Category, category_name, rule.category))
            self.table.setCellWidget(row, IDLE, self._combo(IdleMode, idle_mode_name, rule.idle_mode))
        self._loading = False
        if selected is not None and rules:
            self.table.selectRow(min(selected, len(rules) - 1))

    def _combo(self, values, name, value):
        combo = Choice()
        for item in values:
            combo.addItem(name(item), item.value)
        combo.setCurrentIndex(list(values).index(value))
        combo.currentIndexChanged.connect(self._save_rules)
        return combo

    def _table_rules(self):
        return [
            Rule(
                self.table.item(row, PROGRAMS).text().strip(),
                self.table.item(row, WORDS).text().strip(),
                Category(self.table.cellWidget(row, CATEGORY).currentData()),
                IdleMode(self.table.cellWidget(row, IDLE).currentData()),
            )
            for row in range(self.table.rowCount())
        ]

    def _save_rules(self, *_):
        if not self._loading:
            self._service.set_rules(self._table_rules())

    def _change_rules(self, rules, selected):
        self._show_rules(rules, selected)
        self._save_rules()

    def _add_rule(self):
        """Новое правило встаёт первым, иначе его могут перекрыть старые."""
        rules = [Rule("", "", Category.OTHER)] + self._table_rules()
        self._change_rules(rules, 0)
        self.table.scrollToTop()
        self.table.editItem(self.table.item(0, PROGRAMS))

    def _remove_rule(self):
        row = self._selected_row()
        if row is not None:
            rules = self._table_rules()
            del rules[row]
            self._change_rules(rules, row)

    def _move_rule(self, step):
        row = self._selected_row()
        rules = self._table_rules()
        if row is None or not 0 <= row + step < len(rules):
            return
        rules[row], rules[row + step] = rules[row + step], rules[row]
        self._change_rules(rules, row + step)

    def _selected_row(self):
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    # --- исключения -------------------------------------------------------

    def _build_exclusions(self):
        box = Card(tr("settings.exclusions"))
        layout = box.body
        self.exclusion_list = QListWidget()
        self.exclusion_list.setMaximumHeight(80)
        self.exclusion_list.addItems(self._service.exclusions)
        layout.addWidget(self.exclusion_list)
        row = QHBoxLayout()
        self.exclusion_edit = QLineEdit(placeholderText=tr("settings.example"))
        self.exclusion_edit.returnPressed.connect(self._add_exclusion)
        add, remove = QPushButton(tr("button.add")), QPushButton(tr("button.remove"))
        add.clicked.connect(self._add_exclusion)
        remove.clicked.connect(self._remove_exclusion)
        for widget in (self.exclusion_edit, add, remove):
            row.addWidget(widget)
        layout.addLayout(row)
        return box

    def _exclusions(self):
        return [self.exclusion_list.item(i).text() for i in range(self.exclusion_list.count())]

    def _add_exclusion(self):
        name = self.exclusion_edit.text().strip()
        known = {normalize_program(p) for p in self._exclusions()}
        if name and normalize_program(name) not in known:
            self.exclusion_list.addItem(name)
            self._service.set_exclusions(self._exclusions())
        self.exclusion_edit.clear()

    def _remove_exclusion(self):
        row = self.exclusion_list.currentRow()
        if row >= 0:
            self.exclusion_list.takeItem(row)
            self._service.set_exclusions(self._exclusions())

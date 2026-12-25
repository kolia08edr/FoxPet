"""Вкладка «Настройки»: учёт времени, правила категорий, исключения, история."""

from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QListWidget, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QTimeEdit, QVBoxLayout, QWidget,
)

from fox.core.categories import (
    CATEGORY_NAMES, IDLE_MODE_NAMES, Category, IdleLimits, IdleMode, Rule, normalize_program,
)
from fox.core.character import FREQUENCY_NAMES
from fox.core.reminders import Preferences
from fox.core.text import format_duration
from fox.core.tracker import Status
from fox.system import autostart
from fox.version import VERSION

PROGRAMS, WORDS, CATEGORY, IDLE = range(4)


def describe(observation, last_program=None):
    if observation.status is Status.PAUSED:
        return "Учёт на паузе"
    if observation.status is Status.SKIPPED:
        if last_program is None:
            return "Сейчас: время не считается"
        # Обычно активно само окно лисёнка: показываем, что было до него.
        category = CATEGORY_NAMES[last_program.category]
        return f"Последняя программа: {last_program.program} — {category}"
    text = f"Сейчас: {observation.program} — {CATEGORY_NAMES[observation.category]}"
    if observation.status is Status.IDLE:
        text += " (нет ввода, время не считается)"
    return text


class SettingsTab(QScrollArea):
    update_requested = Signal()

    def __init__(self, service, reminders):
        super().__init__()
        self._service = service
        self._reminders = reminders
        self._loading = False
        content = QWidget()
        layout = QVBoxLayout(content)
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.Shape.NoFrame)
        layout.addWidget(self._build_tracking())
        layout.addWidget(self._build_reminders())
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
        box = QGroupBox("Учёт времени")
        layout = QVBoxLayout(box)
        self.status_label = QLabel()
        self.today_label = QLabel()
        self.today_label.setWordWrap(True)
        layout.addWidget(self.status_label)
        layout.addWidget(self.today_label)

        self.pause_box = QCheckBox("Пауза учёта")
        self.pause_box.setChecked(self._service.paused)
        self.pause_box.toggled.connect(self._service.set_paused)
        layout.addWidget(self.pause_box)

        row = QHBoxLayout()
        row.addWidget(QLabel("Не считать время без ввода дольше:"))
        limits = self._service.limits
        self.limit_spins = {}
        for mode in IdleMode:
            spin = QSpinBox(minimum=1, maximum=240, suffix=" мин")
            spin.setValue(getattr(limits, mode.value))
            spin.valueChanged.connect(self._save_limits)
            self.limit_spins[mode] = spin
            row.addSpacing(8)
            row.addWidget(QLabel(IDLE_MODE_NAMES[mode].lower()))
            row.addWidget(spin)
        row.addStretch()
        layout.addLayout(row)

        self.clear_button = QPushButton("Удалить всю историю…")
        self.clear_button.clicked.connect(self._clear_history)
        layout.addWidget(self.clear_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def refresh_status(self, *_):
        if not self.isVisible():
            return
        self.status_label.setText(describe(self._service.last, self._service.last_program))
        totals = self._service.today_totals()
        parts = [
            f"{CATEGORY_NAMES[c].lower()} {format_duration(totals[c])}"
            for c in Category if totals.get(c, 0) > 0
        ]
        self.today_label.setText("Сегодня: " + (", ".join(parts) or "пока ничего"))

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
        dialog.setWindowTitle("Удаление истории")
        dialog.setText("Удалить всю историю учёта времени?")
        dialog.setInformativeText("Вернуть её будет нельзя. Уровни, монеты, вещи, боссы и настройки останутся.")
        delete = dialog.addButton("Удалить", QMessageBox.ButtonRole.DestructiveRole)
        cancel = dialog.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return dialog.clickedButton() is delete

    # --- напоминания ------------------------------------------------------

    def _build_reminders(self):
        box = QGroupBox("Напоминания, звуки и запуск")
        layout = QVBoxLayout(box)
        preferences = self._reminders.preferences

        self.break_box = QCheckBox("Напоминать о перерыве после")
        self.break_box.setChecked(preferences.break_reminder)
        self.break_spin = QSpinBox(minimum=10, maximum=240, suffix=" мин")
        self.break_spin.setValue(preferences.break_minutes)
        self.summary_box = QCheckBox("Показывать итог дня в")
        self.summary_box.setChecked(preferences.day_summary)
        self.summary_time = QTimeEdit(displayFormat="HH:mm")
        self.summary_time.setTime(QTime.fromString(preferences.summary_time, "HH:mm"))
        for check, value in ((self.break_box, self.break_spin), (self.summary_box, self.summary_time)):
            row = QHBoxLayout()
            row.addWidget(check)
            row.addWidget(value)
            row.addStretch()
            layout.addLayout(row)

        self.sound_box = QCheckBox("Звуки")
        self.sound_box.setChecked(preferences.sounds)
        layout.addWidget(self.sound_box)
        self.remarks_box = QCheckBox("Реплики лисёнка")
        self.remarks_box.setChecked(preferences.remarks)
        self.frequency_box = _QuietComboBox()
        for value, name in FREQUENCY_NAMES.items():
            self.frequency_box.addItem(name, value)
        known = self.frequency_box.findData(preferences.remark_frequency)
        self.frequency_box.setCurrentIndex(known if known >= 0 else self.frequency_box.findData("usual"))
        self.frequency_box.setEnabled(preferences.remarks)
        self.remarks_box.toggled.connect(self.frequency_box.setEnabled)
        row = QHBoxLayout()
        row.addWidget(self.remarks_box)
        row.addWidget(self.frequency_box)
        row.addStretch()
        layout.addLayout(row)
        self.autostart_box = QCheckBox("Запускать вместе с Windows")
        self.autostart_box.setChecked(autostart.is_enabled())
        self.autostart_box.toggled.connect(self._set_autostart)
        layout.addWidget(self.autostart_box)

        for check in (self.break_box, self.summary_box, self.sound_box, self.remarks_box):
            check.toggled.connect(self._save_preferences)
        self.frequency_box.currentIndexChanged.connect(self._save_preferences)
        self.break_spin.valueChanged.connect(self._save_preferences)
        self.summary_time.timeChanged.connect(self._save_preferences)
        return box

    def _build_program(self):
        box = QGroupBox("Программа")
        row = QHBoxLayout(box)
        self.update_button = QPushButton("Обновление…")
        self.update_button.clicked.connect(lambda: self.update_requested.emit())
        row.addWidget(QLabel(f"Версия {VERSION}"))
        row.addWidget(self.update_button)
        row.addStretch()
        return box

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
            QMessageBox.warning(self, "Лисёнок", f"Windows не дала изменить автозапуск:\n{error}")
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(not enabled)
            self.autostart_box.blockSignals(False)

    # --- правила ----------------------------------------------------------

    def _build_rules(self):
        box = QGroupBox("Правила категорий")
        layout = QVBoxLayout(box)
        hint = QLabel(
            "Срабатывает первое подходящее правило сверху. Несколько программ или слов "
            "пишите через запятую. Пустое поле подходит к чему угодно."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        self.table = QTableWidget(0, 4)
        self.table.setMinimumHeight(220)
        self.table.setHorizontalHeaderLabels(
            ["Программы", "Слова в заголовке", "Категория", "Порог без ввода"]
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
        for text, action in (
            ("Добавить", self._add_rule), ("Удалить", self._remove_rule),
            ("Выше", lambda: self._move_rule(-1)), ("Ниже", lambda: self._move_rule(1)),
        ):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, action=action: action())
            self.rule_buttons[text] = button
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
            self.table.setCellWidget(row, CATEGORY, self._combo(CATEGORY_NAMES, rule.category))
            self.table.setCellWidget(row, IDLE, self._combo(IDLE_MODE_NAMES, rule.idle_mode))
        self._loading = False
        if selected is not None and rules:
            self.table.selectRow(min(selected, len(rules) - 1))

    def _combo(self, names, value):
        combo = _QuietComboBox()
        for item, name in names.items():
            combo.addItem(name, item.value)
        combo.setCurrentIndex(list(names).index(value))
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
        box = QGroupBox("Исключения: эти программы не учитываются совсем")
        layout = QVBoxLayout(box)
        self.exclusion_list = QListWidget()
        self.exclusion_list.setMaximumHeight(80)
        self.exclusion_list.addItems(self._service.exclusions)
        layout.addWidget(self.exclusion_list)
        row = QHBoxLayout()
        self.exclusion_edit = QLineEdit(placeholderText="Имя программы, например KeePass.exe")
        self.exclusion_edit.returnPressed.connect(self._add_exclusion)
        add, remove = QPushButton("Добавить"), QPushButton("Удалить")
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


class _QuietComboBox(QComboBox):
    """Не меняет значение, когда вкладку или таблицу прокручивают колесом."""

    def wheelEvent(self, event):
        event.ignore()

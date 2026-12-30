"""Вкладка «Статистика»: время по дням, категориям и программам."""

import math
from datetime import date, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QToolTip, QVBoxLayout, QWidget,
)

from fox.core.categories import Category, category_name
from fox.core.i18n import full_day, number, short_day, tr, weekday
from fox.core.text import format_duration
from fox.ui import theme
from fox.ui.blocks import GAP, MARGIN, Card, Choice

PERIODS = (1, 7, 30)  # дней

# (светлая тема, тёмная тема). Порядок подобран так, чтобы соседние цвета
# различались и при дальтонизме.
COLORS = {
    Category.STUDY: ("#257de0", "#338ced"),
    Category.CREATIVE: ("#f47230", "#e76624"),
    Category.ORDER: ("#00b894", "#00a888"),
    Category.REST: ("#f2a600", "#d28e05"),
    Category.GAMES: ("#ee7fac", "#e24d8b"),
    Category.OTHER: ("#008a17", "#0aac23"),
}


def category_color(category, palette):
    dark = palette.color(QPalette.ColorRole.Window).lightness() < 128
    return QColor(COLORS[category][dark])


def axis_step(hours):
    """Шаг сетки в часах, чтобы линий было не больше пяти."""
    for step in (0.25, 0.5, 1, 2, 3, 6):
        if hours <= step * 4:
            return step
    return 6


def format_hours(hours):
    return (
        tr("format.minutes", n=round(hours * 60)) if hours < 1
        else tr("statistics.hours", n=number(hours))
    )


class DayChart(QWidget):
    """Столбик на каждый день, внутри — категории."""

    LEFT, RIGHT, BOTTOM, TOP, GAP = 48, 16, 24, 8, 2

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(200)
        self.setMouseTracking(True)
        self.days = []  # [(день, {категория: секунды})]

    def show_days(self, days):
        self.days = days
        self.update()

    def _slot_width(self):
        return (self.width() - self.LEFT - self.RIGHT) / max(len(self.days), 1)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        height = self.height() - self.TOP - self.BOTTOM
        longest = max((sum(t.values()) for _, t in self.days), default=0) / 3600
        step = axis_step(longest)
        top = max(math.ceil(longest / step), 1) * step

        text = self.palette().color(QPalette.ColorRole.PlaceholderText)
        grid = QColor(text)
        grid.setAlpha(50)
        for index in range(round(top / step) + 1):
            y = self.TOP + height * (1 - index * step / top)
            painter.setPen(grid)
            painter.drawLine(self.LEFT, round(y), self.width() - self.RIGHT, round(y))
            painter.setPen(text)
            painter.drawText(
                QRectF(0, y - 10, self.LEFT - 8, 20),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                format_hours(index * step) if index else "0",
            )

        slot = self._slot_width()
        bar = min(slot * 0.6, 40)
        label_every = 1 if len(self.days) <= 7 else 5
        for index, (day, totals) in enumerate(self.days):
            x = self.LEFT + slot * index + (slot - bar) / 2
            self._draw_bar(painter, x, bar, height / (top * 3600), totals)
            if (len(self.days) - 1 - index) % label_every == 0:
                label = short_day(day)
                if len(self.days) <= 7:
                    label = f"{weekday(day)} {label}"
                painter.setPen(text)
                painter.drawText(
                    QRectF(x + bar / 2 - 40, self.height() - self.BOTTOM + 4, 80, 20),
                    Qt.AlignmentFlag.AlignHCenter, label,
                )

    def _draw_bar(self, painter, x, width, scale, totals):
        parts = [(c, totals[c] * scale) for c in Category if totals.get(c, 0) > 0]
        y = self.height() - self.BOTTOM
        painter.setPen(Qt.PenStyle.NoPen)
        for index, (category, size) in enumerate(parts):
            painter.setBrush(category_color(category, self.palette()))
            last = index == len(parts) - 1
            # Между частями — просвет; сверху столбик скруглён.
            rect = QRectF(x, y - size, width, max(size - (0 if index == 0 else self.GAP), 1))
            path = QPainterPath()
            radius = min(4, theme.current().radius, rect.height(), width / 2) if last else 0
            path.addRoundedRect(rect, radius, radius)
            if radius:
                path.addRect(rect.adjusted(0, radius, 0, 0))
            path.setFillRule(Qt.FillRule.WindingFill)
            painter.drawPath(path)
            y -= size

    def tooltip_at(self, x):
        index = int((x - self.LEFT) // self._slot_width())
        if x < self.LEFT or not 0 <= index < len(self.days):
            return ""
        day, totals = self.days[index]
        lines = [tr("statistics.tip", weekday=weekday(day), day=full_day(day),
                    time=format_duration(sum(totals.values())))]
        lines += [
            tr("statistics.row", name=category_name(c), time=format_duration(totals[c]))
            for c in Category if totals.get(c, 0) > 0
        ]
        return "\n".join(lines)

    def mouseMoveEvent(self, event):
        QToolTip.showText(event.globalPosition().toPoint(), self.tooltip_at(event.position().x()), self)


class StatisticsTab(QWidget):
    week_requested = Signal()

    def __init__(self, service):
        super().__init__()
        self._service = service
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, GAP, MARGIN, MARGIN)
        layout.setSpacing(GAP)
        top = Card()
        row = QHBoxLayout()
        self.period_box = Choice()
        for days in PERIODS:
            name = tr("statistics.today") if days == 1 else tr("statistics.days", n=days)
            self.period_box.addItem(name, days)
        self.period_box.currentIndexChanged.connect(self.refresh)
        self.total_label = QLabel()
        row.addWidget(self.period_box)
        row.addSpacing(12)
        row.addWidget(self.total_label)
        row.addStretch()
        self.week_button = QPushButton(tr("week.title"))
        self.week_button.clicked.connect(lambda: self.week_requested.emit())
        row.addWidget(self.week_button)
        top.body.addLayout(row)
        self.chart = DayChart()
        top.body.addWidget(self.chart, stretch=1)
        self._top = top
        layout.addWidget(top)
        bottom = Card()
        tables = QHBoxLayout()
        tables.setSpacing(24)
        self.category_table = self._table(tr("statistics.category"))
        self.program_table = self._table(tr("statistics.program"))
        tables.addWidget(self.category_table)
        tables.addWidget(self.program_table)
        bottom.body.addLayout(tables)
        layout.addWidget(bottom, stretch=1)
        service.observed.connect(self.refresh)
        theme.news.changed.connect(self.refresh)  # у категорий на тёмном свои цвета

    @staticmethod
    def _table(title):
        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels([title, tr("statistics.time")])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().hide()
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        table.setShowGrid(False)
        return table

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self, *_):
        if not self.isVisible():
            return
        count = self.period_box.currentData()
        today = date.today()
        first = today - timedelta(days=count - 1)
        by_day, programs = self._service.statistics(first, today)

        self.chart.setVisible(count > 1)
        self.layout().setStretchFactor(self._top, 1 if count > 1 else 0)
        self.chart.show_days(
            [(day, by_day.get(day, {})) for day in (first + timedelta(days=i) for i in range(count))]
        )
        totals = {c: sum(t.get(c, 0) for t in by_day.values()) for c in Category}
        self.total_label.setText(tr("statistics.total", time=format_duration(sum(totals.values()))))
        self._fill(self.category_table, [
            (category_name(c), totals[c], category_color(c, self.palette())) for c in Category
        ])
        self._fill(self.program_table, [(name, seconds, None) for name, seconds in programs])

    @staticmethod
    def _fill(table, rows):
        table.setRowCount(len(rows))
        for index, (name, seconds, color) in enumerate(rows):
            item = QTableWidgetItem(name)
            if color:
                swatch = QPixmap(12, 12)
                swatch.fill(color)
                item.setIcon(QIcon(swatch))
            table.setItem(index, 0, item)
            time = QTableWidgetItem(format_duration(seconds))
            time.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            table.setItem(index, 1, time)

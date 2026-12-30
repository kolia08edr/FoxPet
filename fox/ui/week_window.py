"""Окно «Итоги недели»: карточка, прошлые недели, картинка в файл или в буфер обмена."""

from datetime import timedelta
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QFileDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
    QVBoxLayout, QWidget,
)

from fox.core.i18n import tr, week_text
from fox.ui import theme
from fox.ui.blocks import MARGIN, give_role, soften
from fox.ui.week_card import Card, CardView, colors_for

NOTE_MS = 4000


class WeekWindow(QWidget):
    def __init__(self, weeks, looks, icon):
        """weeks — WeekService, looks() — внешность питомцев, которых видно."""
        super().__init__()
        self._weeks = weeks
        self._looks = looks
        self.monday = weeks.last_week
        self.setWindowTitle(tr("week.title"))
        self.setWindowIcon(icon)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        layout.setSpacing(16)

        row = QHBoxLayout()
        self.earlier_button, self.later_button = QPushButton("‹"), QPushButton("›")
        self.earlier_button.setToolTip(tr("week.earlier"))
        self.later_button.setToolTip(tr("week.later"))
        for button, step in ((self.earlier_button, -7), (self.later_button, 7)):
            give_role(button, "small")
            button.clicked.connect(lambda _=False, days=step: self._turn(days))
        self.week_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.earlier_button)
        row.addWidget(self.week_label, stretch=1)
        row.addWidget(self.later_button)
        layout.addLayout(row)

        self.view = CardView()
        self._scroll = QScrollArea()  # на небольшом экране карточка прокручивается
        self._scroll.setWidget(self.view)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self._scroll, stretch=1)

        row = QHBoxLayout()
        self.note_label = soften(QLabel())
        self.copy_button, self.save_button = QPushButton(tr("week.copy")), QPushButton(tr("week.save"))
        self.copy_button.clicked.connect(self._copy)
        self.save_button.clicked.connect(self._save)
        row.addWidget(self.note_label, stretch=1)
        row.addWidget(self.copy_button)
        row.addWidget(self.save_button)
        layout.addLayout(row)
        self._note_timer = QTimer(self, singleShot=True, interval=NOTE_MS)
        self._note_timer.timeout.connect(self.note_label.clear)
        theme.news.changed.connect(self._repaint)

    def open(self, monday=None):
        self.monday = monday or self._weeks.last_week
        self.refresh()
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh(self):
        weeks = self._weeks
        self.week_label.setText(week_text(self.monday))
        self.earlier_button.setEnabled(self.monday > weeks.first_week)
        self.later_button.setEnabled(self.monday < weeks.this_week)
        self.view.show_card(Card(weeks.week(self.monday), self._looks(), colors_for(self.palette())))
        self.note_label.clear()
        size = self.view.size()
        room = self.screen().availableSize()
        self._scroll.setMinimumWidth(size.width() + 4)
        self._scroll.setMinimumHeight(min(size.height() + 4, room.height() - 170))
        self.adjustSize()

    def _repaint(self):
        """Стиль сменился: у карточки есть светлый и тёмный вид."""
        if self.isVisible():
            self.refresh()

    def _turn(self, days):
        self.monday += timedelta(days=days)
        self.refresh()

    def _copy(self):
        QApplication.clipboard().setImage(self.view.card.image())
        self._note("week.copied")

    def _save(self):
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        name = tr("week.file", day=self.monday.isoformat())
        path, _ = QFileDialog.getSaveFileName(
            self, tr("week.save").rstrip("…"), str(Path(folder) / f"FoxPet {name}.png"),
            f"{tr('week.images')} (*.png)",
        )
        if not path:
            return
        if self.view.card.image().save(path, "PNG"):
            self._note("week.saved")
        else:
            QMessageBox.warning(self, "FoxPet", tr("week.not_saved"))

    def _note(self, key):
        self.note_label.setText(tr(key))
        self._note_timer.start()

"""Сундук дня на вкладке «Герой»: сколько осталось до него и кнопка."""

from PySide6.QtWidgets import QGroupBox, QHBoxLayout, QLabel, QProgressBar, QPushButton

from fox.core.text import format_duration


class ChestBox(QGroupBox):
    def __init__(self, daily, open_chests):
        """open_chests() — открыть всё, что ждёт."""
        super().__init__("Сундук дня")
        self._daily = daily
        row = QHBoxLayout(self)
        self.bar = QProgressBar()
        self.text_label = QLabel()
        self.button = QPushButton("Открыть")
        self.button.clicked.connect(lambda: open_chests())
        row.addWidget(self.bar, stretch=1)
        row.addWidget(self.text_label, stretch=1)
        row.addWidget(self.button)
        daily.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        ready, needed, given = self._daily.chest_state()
        chests = self._daily.chests
        self.setVisible(bool(needed or chests))
        self.button.setVisible(bool(chests))
        self.button.setText(f"Открыть все ({chests})" if chests > 1 else "Открыть")
        self.bar.setVisible(bool(needed) and not given and not chests)
        self.text_label.setVisible(not self.bar.isVisibleTo(self))
        self.text_label.setText(
            "Полон монет и ждёт вас. Его можно открыть и щелчком по питомцу с сундуком." if chests
            else "Сегодняшний уже открыт. Завтра будет новый."
        )
        self.bar.setRange(0, max(round(needed), 1))
        self.bar.setValue(int(ready))
        self.bar.setFormat(f"{format_duration(ready)} из {format_duration(needed)} полезного времени")

"""Красит окна программы выбранным стилем. Цвета и размеры лежат в fox/core/styles.py."""

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFontDatabase, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication, QWidget

from fox.core.styles import DEFAULT, STYLES, blend, known
from fox.paths import ASSETS_DIR

FONT_PATH = ASSETS_DIR / "fonts" / "PressStart2P-Regular.ttf"


class _News(QObject):
    changed = Signal()  # окна уже перекрашены


news = _News()
_style = DEFAULT
_theme = STYLES[DEFAULT].light
_painted = None  # чем уже покрашено приложение


def current():
    """Theme, которым сейчас покрашены окна."""
    return _theme


def style():
    return _style


def use(name):
    """Красит все окна сразу. Незнакомый стиль заменяет тот, что по умолчанию."""
    global _style
    _style = known(name)
    hints = QGuiApplication.styleHints()
    always_dark = STYLES[_style].light is None
    # Вместе с ним темнеет и заголовок окна. Unknown — снова как в Windows.
    hints.setColorScheme(Qt.ColorScheme.Dark if always_dark else Qt.ColorScheme.Unknown)
    _paint()


def _paint(*_):
    global _theme, _painted
    app = QApplication.instance()
    if _painted is None:
        QGuiApplication.styleHints().colorSchemeChanged.connect(_paint)
        app.focusChanged.connect(_mark_focus)
    dark = QGuiApplication.styleHints().colorScheme() is Qt.ColorScheme.Dark
    theme = STYLES[_style].theme(dark)
    if theme is _painted:
        return
    _theme = _painted = theme
    if theme.heading_font and theme.heading_font not in QFontDatabase.families():
        QFontDatabase.addApplicationFont(str(FONT_PATH))  # только для программы, не в систему
    app.setPalette(_palette(theme))
    app.setStyleSheet(_sheet(theme))
    news.changed.emit()


def _mark_focus(old, new):
    """Рамка видна, когда по окну ходят клавишей Tab, а после щелчка мышью не мешает."""
    for widget, ring in ((old, False), (new, True)):
        if not isinstance(widget, QWidget):
            continue
        ring = ring and widget.window().testAttribute(Qt.WidgetAttribute.WA_KeyboardFocusChange)
        if bool(widget.property("ring")) != ring:
            widget.setProperty("ring", ring)
            restyle(widget)


def restyle(widget):
    """После смены свойства, от которого зависит вид."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def _palette(theme):
    role = QPalette.ColorRole
    palette = QPalette()
    for color, roles in (
        (theme.window, (role.Window,)),
        (theme.text, (role.WindowText, role.Text, role.ToolTipText, role.BrightText)),
        (theme.muted, (role.PlaceholderText,)),
        (theme.card, (role.Base, role.ToolTipBase)),
        (theme.track, (role.AlternateBase, role.Mid, role.Midlight)),
        (theme.button, (role.Button, role.Light)),
        (theme.button_text, (role.ButtonText,)),
        (theme.accent, (role.Highlight, role.Accent)),
        (theme.on_accent, (role.HighlightedText,)),
        (theme.mark, (role.Link, role.LinkVisited)),
        (blend(theme.window, "#000000", 0.4), (role.Dark, role.Shadow)),
    ):
        for one in roles:
            palette.setColor(one, QColor(color))
    for one in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, one, QColor(theme.muted))
    return palette


def _sheet(t):
    heading = f'font-family: "{t.heading_font}"; font-weight: normal;' if t.heading_font else (
        "font-weight: bold;"
    )
    hover, pressed = blend(t.button, t.text, 0.1), blend(t.button, t.text, 0.2)
    faded = blend(t.button, t.card, 0.65)  # недоступная кнопка
    faded_text = blend(t.muted, t.card, 0.25)
    outline = t.frame or blend(t.card, t.text, 0.2)
    if t.edge:
        button = f"border: none; border-bottom: 3px solid {t.edge}; padding: 7px 16px 4px 16px;"
        button_off = f"border-bottom: 3px solid {blend(t.edge, t.card, 0.65)};"
    else:
        button, button_off = "border: 2px solid transparent; padding: 5px 14px;", ""
    if t.tab_plate:
        tab = "border: 2px solid transparent; padding: 5px 12px;"
        tab_on = f"background: {t.card}; color: {t.text};"
    else:
        tab = "border: 2px solid transparent; padding: 5px 10px;"
        tab_on = f"color: {t.text}; border-bottom: 2px solid {t.mark}; border-radius: 0;"
    small = max(t.radius // 2, 0)
    return f"""
QToolTip {{ background: {t.card}; color: {t.text}; border: 1px solid {outline}; padding: 6px; }}

QLabel[role="title"] {{ {heading} font-size: {t.title_size}px; }}
QLabel[role="section"] {{ {heading} font-size: {t.section_size}px; }}
QLabel[role="big"] {{ font-weight: bold; font-size: 17px; }}
QLabel[role="muted"] {{ color: {t.muted}; }}
QLabel[role="plate"] {{ background: {t.plate}; border-radius: {t.radius}px; }}
Bubble {{ color: {t.text}; font-size: 10pt; }}

QTabWidget::pane {{ border: none; }}
QTabWidget::tab-bar {{ left: 20px; }}
QTabBar {{ outline: none; {heading} font-size: {t.tab_size}px; }}
QTabBar::tab {{ background: transparent; color: {t.muted}; {tab}
    border-radius: {t.radius}px; margin: 12px 4px 0 0; }}
QTabBar::tab:hover {{ color: {t.text}; }}
QTabBar::tab:selected {{ {tab_on} }}
QTabBar[ring="true"]::tab:selected {{ border: 2px solid {t.mark}; }}

QPushButton {{ background: {t.button}; color: {t.button_text}; border-radius: {t.radius}px;
    min-width: 86px; outline: none; {button} }}
QPushButton[role="small"] {{ min-width: 20px; max-width: 20px; padding-left: 6px; padding-right: 6px; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:pressed {{ background: {pressed}; }}
QPushButton[ring="true"] {{ border: 2px solid {t.mark}; padding: 5px 14px; }}
QPushButton:disabled {{ background: {faded}; color: {faded_text}; {button_off} }}
QPushButton::menu-indicator {{ image: none; width: 0; }}

QLineEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {{ background: {t.track}; color: {t.text};
    border: 2px solid transparent; border-radius: {t.radius}px; padding: 4px 8px;
    selection-background-color: {t.accent}; selection-color: {t.on_accent}; }}
QLineEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus {{ border-color: {t.mark}; }}
QComboBox[ring="true"] {{ border-color: {t.mark}; }}
QLineEdit:disabled, QAbstractSpinBox:disabled, QComboBox:disabled {{ color: {t.muted};
    background: {blend(t.track, t.card, 0.6)}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ background: transparent;
    border: none; width: 22px; }}
QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox::drop-down {{ background: transparent; border: none; width: 22px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBoxPrivateContainer {{ background: {t.card}; border: 1px solid {outline}; }}
QComboBox QAbstractItemView {{ background: {t.card}; color: {t.text}; outline: none;
    border: none; border-radius: 0; padding: 3px;
    selection-background-color: {t.accent}; selection-color: {t.on_accent}; }}
QTableWidget QLineEdit {{ border: none; border-radius: 0; padding: 0 2px; }}
QTableWidget QComboBox {{ border-radius: {small}px; margin: 1px; padding: 1px 20px 1px 6px; }}

QCheckBox {{ outline: none; spacing: 8px; padding: 2px; }}
QCheckBox:disabled {{ color: {t.muted}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; background: {t.track};
    border: 2px solid {t.muted}; border-radius: {small}px; }}
QCheckBox::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
QCheckBox::indicator:disabled {{ border-color: {t.track}; }}
QCheckBox::indicator:checked:disabled {{ background: {t.track}; }}

QScrollArea, QScrollArea > QWidget > QWidget[role="page"] {{ background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}
QTableWidget, QListWidget {{ background: transparent; color: {t.text}; border: none;
    gridline-color: {t.track}; outline: none; }}
QListWidget {{ background: {t.track}; border: 2px solid transparent;
    border-radius: {t.radius}px; padding: 4px; }}
QTableWidget[ring="true"], QListWidget[ring="true"] {{ border: 2px solid {t.mark}; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: {t.accent};
    color: {t.on_accent}; }}
QHeaderView, QHeaderView::section {{ background: transparent; color: {t.muted}; border: none; }}
QHeaderView::section {{ border-bottom: 1px solid {t.track}; padding: 4px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

QScrollBar {{ background: transparent; border: none; }}
QScrollBar:vertical {{ width: 12px; }}
QScrollBar:horizontal {{ height: 12px; }}
QScrollBar::handle {{ background: {blend(t.track, t.muted, 0.35)}; border-radius: {small and 4}px;
    margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::handle:hover {{ background: {t.muted}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QMenu {{ background: {t.card}; color: {t.text}; border: 1px solid {outline}; padding: 5px; }}
QMenu::item {{ padding: 6px 24px 6px 28px; border-radius: {small}px; background: transparent; }}
QMenu::item:selected {{ background: {t.button}; color: {t.button_text}; }}
QMenu::item:disabled {{ background: transparent; color: {faded_text}; }}
QMenu::separator {{ height: 1px; background: {outline}; margin: 5px 8px; }}
QMenu::indicator {{ width: 9px; height: 9px; left: 8px; border: 2px solid {t.muted};
    border-radius: {min(small, 4)}px; }}
QMenu::indicator:checked {{ background: {t.accent}; border-color: {t.accent}; }}
"""

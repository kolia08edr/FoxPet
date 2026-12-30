"""Стили программы: контраст, выбор в настройках, переключение на ходу, шрифт, полоски и размеры окна."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from dataclasses import fields

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QRawFont
from PySide6.QtWidgets import QApplication

from fox.app import FoxApp
from fox.core import i18n
from fox.core.balance import load_balance
from fox.core.i18n import tr
from fox.core.phrases import load_phrases
from fox.core.species import load_species
from fox.core.styles import DEFAULT, STYLES, blend, contrast, known
from fox.core.trips import Length
from fox.storage.database import Database
from fox.ui import theme
from fox.ui.blocks import Bar

BALANCE, KINDS = load_balance(), load_species()
PHRASES = {kind.id: load_phrases(species=kind, kinds=KINDS) for kind in KINDS}
THEMES = {
    f"{name}-{'dark' if look.dark else 'light'}": look
    for name, style in STYLES.items() for look in (style.dark, style.light) if look
}


@pytest.fixture
def qt():
    app = QApplication.instance() or QApplication([])
    yield app
    theme.use(DEFAULT)
    i18n.use("ru")


@pytest.fixture
def folder(tmp_path):
    db = Database(tmp_path / "fox.db", "fox", "ru")
    db.add_coins(9999)
    db.close()
    return tmp_path


@pytest.fixture
def start(qt, folder, monkeypatch):
    monkeypatch.setattr("fox.app.sound.play", lambda name: None)
    running = []

    def stop():
        while running:
            app = running.pop()
            app.main_window.close()
            app.close()
            for window in (app.pet_window, app.friend_window):
                window.close()

    def run():
        stop()
        running.append(FoxApp(qt, folder, BALANCE, KINDS, PHRASES))
        return running[-1]

    yield run
    stop()


def pick(app, name):
    box = app.main_window.settings_tab.style_box
    box.setCurrentIndex(box.findData(name))
    box.activated.emit(box.currentIndex())
    QApplication.processEvents()


def test_contrast_is_counted_as_in_wcag():
    assert contrast("#000000", "#ffffff") == pytest.approx(21)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)
    assert blend("#000000", "#ff8000", 0.5) == "#804000"


@pytest.mark.parametrize("look", THEMES.values(), ids=THEMES)
def test_every_text_can_be_read(look):
    pairs = {
        "текст": (look.text, look.window), "текст в блоке": (look.text, look.card),
        "второстепенный": (look.muted, look.window),
        "второстепенный в блоке": (look.muted, look.card),
        "число на пустой части": (look.text, look.track),
        "число на заполненной части": (look.on_accent, look.accent),
        "кнопка": (look.button_text, look.button),
        "подпись в сценке": (look.ground_text, look.ground),
    }
    weak = {name: round(contrast(*pair), 2) for name, pair in pairs.items() if contrast(*pair) < 4.5}
    assert not weak
    assert contrast(look.mark, look.card) >= 3 and contrast(look.mark, look.window) >= 3
    assert contrast("#3a2130", look.plate) >= 4.5  # тёмный контур вещей на подложке


def test_colors_are_written_the_same_way():
    for look in THEMES.values():
        for field in fields(look):
            value = getattr(look, field.name)
            if isinstance(value, str) and value.startswith("#"):
                assert len(value) == 7 and value == value.lower()
                int(value[1:], 16)


def test_default_style_and_unknown_one():
    assert DEFAULT == "warm" and set(STYLES) == {"warm", "strict", "pixel"}
    assert known("strict") == "strict" and known("из будущего") == DEFAULT


@pytest.mark.parametrize("language", i18n.languages())
def test_every_style_has_a_name(qt, language):
    i18n.use(language)
    names = [tr(f"style.{name}") for name in STYLES]
    assert len(set(names)) == len(STYLES) and not any(name.startswith("style.") for name in names)


def test_database_without_a_style_gets_the_default(tmp_path):
    db = Database(tmp_path / "fox.db", "fox", "ru")
    assert db.style() == DEFAULT
    db.save_style("pixel")
    db.close()
    db = Database(tmp_path / "fox.db", "fox", "ru")
    assert db.style() == "pixel"
    db.save_style("из будущего")
    assert db.style() == DEFAULT
    db.close()


def test_style_changes_at_once_and_stays(start):
    app = start()
    window = app.main_window
    window.show()
    window.setCurrentIndex(4)
    tab, size = window.settings_tab, window.size()
    assert theme.style() == "warm" and tab.style_box.currentData() == "warm"
    for name in ("pixel", "strict", "warm", "pixel"):
        pick(app, name)
        look = theme.current()
        assert theme.style() == app.database.style() == name
        shown = window.grab().toImage().pixelColor(3, 300).name()
        assert shown == look.window
        assert window.settings_tab is tab and window.size() == size  # вкладки не собираются заново
    app = start()
    assert theme.style() == "pixel"
    assert app.main_window.settings_tab.style_box.currentData() == "pixel"


def test_only_the_warm_style_follows_windows(qt):
    for name in STYLES:
        theme.use(name)
        for scheme in (Qt.ColorScheme.Dark, Qt.ColorScheme.Light):
            theme._theme = theme._painted = None
            real, theme.QGuiApplication = theme.QGuiApplication, _Windows(scheme)
            try:
                theme._paint()
            finally:
                theme.QGuiApplication = real
            assert theme.current() is STYLES[name].theme(scheme is Qt.ColorScheme.Dark)
    assert STYLES["strict"].light is None and STYLES["pixel"].light is None


class _Windows:
    """Вместо настоящей темы Windows: её тесты не меняют."""

    def __init__(self, scheme):
        self._scheme = scheme

    def styleHints(self):
        return self

    def colorScheme(self):
        return self._scheme

    @property
    def colorSchemeChanged(self):
        return self

    def connect(self, slot):
        pass


def test_pixel_font_is_taken_from_the_file(qt):
    assert (theme.FONT_PATH.parent / "OFL.txt").is_file()
    font = QRawFont(str(theme.FONT_PATH), 16)
    assert font.isValid()
    letters = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя0123456789Aa:"
    assert [c for c in letters if not font.supportsCharacter(ord(c))] == []
    theme.use("pixel")
    assert STYLES["pixel"].dark.heading_font in QFontDatabase.families()


def test_bar_shows_numbers(qt):
    bar = Bar()
    bar.setFormat("101 / 180")
    bar.show_share(101 / 180)
    assert bar.text() == "101 / 180" and bar.share == pytest.approx(101 / 180, abs=0.01)
    assert bar.height() == 20 or bar.minimumHeight() == 20


@pytest.mark.parametrize("name", STYLES)
def test_bar_is_painted_from_empty_to_full(qt, name):
    theme.use(name)
    look, bar = theme.current(), Bar()
    bar.resize(300, 20)
    seen = []
    for share in (0, 0.5, 1):
        bar.show_share(share)
        picture = bar.grab().toImage()
        seen.append([picture.pixelColor(x, 10).name() for x in (30, 90, 270)])
    assert seen[0] == [look.track] * 3
    assert seen[1] == [look.accent, look.accent, look.track]
    assert seen[2] == [look.accent] * 3


@pytest.mark.parametrize("language", i18n.languages())
def test_hero_fits_the_window_in_every_style(start, language):
    app = start()
    app._change_language(language)
    app._translate()
    app.game.choose_second(KINDS[1])
    window = app.main_window
    window.resize(760, 680)
    window.show()
    app._show_chest()
    for on_trip in (False, True):
        if on_trip:
            app.focus.start()
            app.trips.start(Length.LONG)
        for name in STYLES:
            pick(app, name)
            hero = window.hero_tab
            assert hero.minimumSizeHint().width() <= hero.width() <= 760, name
            assert hero.minimumSizeHint().height() <= hero.height(), name
    app.focus.stop()

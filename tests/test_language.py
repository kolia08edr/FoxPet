"""Языки: полнота перевода, подстановки, числа, переключение и английское окно без кириллицы."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
import shutil
import string
import textwrap
from datetime import date, datetime

import pytest
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QComboBox, QGroupBox, QLabel, QLineEdit, QTableWidget, QTabWidget,
    QWidget,
)

from fox import updater
from fox.app import FoxApp
from fox.core import i18n
from fox.core.balance import load_balance
from fox.core.categories import Category
from fox.core.i18n import grouped, number, tr, tx
from fox.core.phrases import load_phrases
from fox.core.quests import Repeat
from fox.core.skills import Skill
from fox.core.species import CASES, load_species
from fox.core.tasks import load_tasks
from fox.core.text import format_coins, format_days
from fox.core.tracker import Segment
from fox.core.trips import MAX_STORY, load_trips
from fox.storage.database import Database, stored_language
from fox.ui.bubble import CHAT_WIDTH
from fox.ui.species_cards import ChoiceWindow

BALANCE, KINDS, TRIPS = load_balance(), load_species(), load_trips()
PHRASES = {kind.id: load_phrases(species=kind, kinds=KINDS) for kind in KINDS}
CYRILLIC = re.compile("[а-яёА-ЯЁ]")
FOREIGN = [code for code in i18n.languages() if code != "ru"]


@pytest.fixture(autouse=True)
def russian_again():
    yield
    i18n.use("ru")


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def content():
    """Все тексты файлов config, которые видит человек."""
    import tomllib

    data = tomllib.loads((i18n.LANG_DIR.parent / "phrases.toml").read_text(encoding="utf-8-sig"))
    for section in data.values():
        if isinstance(section, dict):
            for name in ("phrases", "gentle"):
                yield from section.get(name, ())
    for kind in KINDS:
        yield kind.description
        yield from (kind.names[case] for case in CASES)
        for section in kind.phrases.values():
            for name in ("phrases", "gentle"):
                yield from section.get(name, ())
    for item in (*BALANCE.items, *BALANCE.quests, *BALANCE.achievements, *load_tasks()):
        yield item.title
    for stories in TRIPS.stories.values():
        yield from stories
    for item in TRIPS.souvenirs:
        yield from (item.title, item.about)


# --- полнота ----------------------------------------------------------------


@pytest.mark.parametrize("code", FOREIGN)
def test_every_caption_is_translated(code):
    base, other = (i18n._language(name).texts for name in ("ru", code))
    assert set(base) == set(other)
    for key, text in base.items():
        translated = other[key]
        assert isinstance(text, dict) == isinstance(translated, dict), key
        forms = [text.values(), translated.values()] if isinstance(text, dict) else [[text], [translated]]
        if key.startswith("format."):
            continue  # порядок и состав даты у языков разный
        wanted, got = ({name for form in group for name in fields(form)} for group in forms)
        assert got == wanted, key


@pytest.mark.parametrize("code", FOREIGN)
def test_every_text_from_the_files_is_translated(code):
    translations = i18n._language(code).content
    texts = set(content())
    assert len(texts) > 300
    assert not [text for text in texts if text not in translations]
    for text in texts:
        assert fields(translations[text]) == fields(i18n.CHOICE.sub("", text)), text


def test_no_cyrillic_in_english():
    language = i18n._language("en")
    texts = [*language.content.values()]
    for text in language.texts.values():
        texts += text.values() if isinstance(text, dict) else [text]
    assert not [text for text in texts if CYRILLIC.search(text)]


@pytest.mark.parametrize("code", FOREIGN)
def test_translations_fit_the_bubble(code):
    translations = i18n._language(code).content
    stories = {text for stories in TRIPS.stories.values() for text in stories}
    assert max(len(translations[text]) for text in stories) <= MAX_STORY
    import tomllib

    data = tomllib.loads((i18n.LANG_DIR.parent / "phrases.toml").read_text(encoding="utf-8-sig"))
    sections = [section for section in data.values() if isinstance(section, dict)]
    phrases = [t for section in sections for name in ("phrases", "gentle") for t in section.get(name, ())]
    phrases += [
        t for kind in KINDS for section in kind.phrases.values()
        for name in ("phrases", "gentle") for t in section.get(name, ())
    ]
    long = [translations[t] for t in phrases if len(textwrap.wrap(translations[t], CHAT_WIDTH)) > 4]
    assert not long


# --- числа и слова ----------------------------------------------------------


def test_plurals_and_numbers():
    assert [format_coins(n) for n in (1, 3, 11, 21, 25)] == [
        "1 монета", "3 монеты", "11 монет", "21 монета", "25 монет",
    ]
    assert (number(1.5), grouped(12345), grouped(1234)) == ("1,5", "12 345", "1234")
    i18n.use("en")
    assert [format_days(n) for n in (0, 1, 2, 21)] == ["0 days", "1 day", "2 days", "21 days"]
    assert (number(1.5), grouped(12345)) == ("1.5", "12,345")


def test_dates():
    day, week = date(2026, 12, 30), date(2026, 12, 28)
    assert i18n.day_text(day) == "30 декабря" and i18n.week_text(week) == "28 декабря – 3 января 2027"
    i18n.use("en")
    assert i18n.day_text(day) == "December 30" and i18n.weekday(day) == "Wed"
    assert i18n.week_text(date(2026, 12, 14)) == "December 14–20, 2026"


def test_language_of_windows():
    chosen = {code: i18n.language_for(code) for code in ("ru", "uk", "be", "en", "de", "")}
    assert chosen == {"ru": "ru", "uk": "ru", "be": "ru", "en": "en", "de": "en", "": "en"}


def test_text_of_the_user_stays(monkeypatch):
    i18n.use("en")
    assert tx("Моя собственная фраза про кота") == "Моя собственная фраза про кота"


def test_a_new_language_is_only_a_folder(monkeypatch, tmp_path):
    shutil.copytree(i18n.LANG_DIR, tmp_path / "lang")
    folder = tmp_path / "lang" / "de"
    folder.mkdir()
    (folder / "ui.toml").write_text(
        '[language]\nname = "Deutsch"\nwindows = ["de"]\nplural = "one_other"\ndecimal = ","\n'
        '[window]\nhero = "Held"\n', encoding="utf-8",
    )
    monkeypatch.setattr(i18n, "LANG_DIR", tmp_path / "lang")
    monkeypatch.setattr(i18n, "_loaded", {})
    assert i18n.languages()["de"] == "Deutsch" and i18n.language_for("de") == "de"
    i18n.use("de")
    assert tr("window.hero") == "Held" and tr("window.quests") == "Квесты"  # чего нет — по-русски
    (folder / "ui.toml").write_text("сломано", encoding="utf-8")
    monkeypatch.setattr(i18n, "_loaded", {})
    assert "de" not in i18n.languages() and i18n.use("de") == "ru"


# --- база -------------------------------------------------------------------


def test_old_users_keep_russian(tmp_path):
    path = tmp_path / "fox.db"
    assert stored_language(path) is None
    db = Database(path, "fox")
    db._db.execute("DELETE FROM settings WHERE key = 'language'")
    db.close()
    assert stored_language(path) == "ru"
    db = Database(path, language="en")  # на готовую базу не влияет
    assert db.language() == "ru"
    db.save_language("en")
    db.close()
    assert stored_language(path) == "en"


def test_the_updater_speaks_the_same_language(tmp_path):
    Database(tmp_path / "fox.db", "fox", "en").close()
    updater._use_language(["--data-dir", str(tmp_path)])
    assert i18n.current() == "en"
    updater._use_language(["--data-dir"])
    assert i18n.current() == "ru"


# --- окна -------------------------------------------------------------------


def captions(window):
    """Весь текст, который видно в окне и подсказках."""
    for widget in [window, *window.findChildren(QWidget)]:
        yield widget.toolTip()
        yield widget.windowTitle()
        if isinstance(widget, (QLabel, QAbstractButton)):
            yield widget.text()
        elif isinstance(widget, QGroupBox):
            yield widget.title()
        elif isinstance(widget, QLineEdit):
            yield from (widget.text(), widget.placeholderText())
        elif isinstance(widget, QComboBox):
            yield from (widget.itemText(i) for i in range(widget.count()))
        elif isinstance(widget, QTabWidget):
            yield from (widget.tabText(i) for i in range(widget.count()))
        elif isinstance(widget, QTableWidget):
            for column in range(widget.columnCount()):
                yield widget.horizontalHeaderItem(column).text()
                for row in range(widget.rowCount()):
                    if item := widget.item(row, column):
                        yield item.text()


def menu_texts(menu):
    for action in menu.actions():
        yield action.text()
        if action.menu():
            yield from menu_texts(action.menu())


@pytest.fixture
def app(monkeypatch, tmp_path):
    qt = QApplication.instance() or QApplication([])
    monkeypatch.setattr("fox.app.sound.play", lambda name: None)
    db = Database(tmp_path / "fox.db", "fox", "en")
    now = datetime.now().replace(hour=12)
    for category in Category:
        db.save_segment(Segment("a.exe", category, now, now, 7200))
    db.add_custom_quest("Полить кактус", Repeat.DAY, Skill.ORDER)
    db.add_boss("Экзамен", Category.STUDY, 1000)
    db.add_coins(9999)
    db.close()
    app = FoxApp(qt, tmp_path, BALANCE, KINDS, PHRASES)
    yield app
    app.main_window.close()
    app.close()
    for window in (app.pet_window, app.friend_window):
        window.close()


OWN = ("Полить кактус", "Экзамен", "Русский")


def cyrillic(texts):
    return [text for text in texts if CYRILLIC.search(text) and not any(own in text for own in OWN)]


def show_all(app):
    app.main_window.show()
    for index in range(app.main_window.count()):
        app.main_window.setCurrentIndex(index)
        QApplication.processEvents()


def test_english_interface_has_no_cyrillic(app):
    said = []
    app.bubble.say = said.append
    app.game.choose_second(KINDS[1])
    show_all(app)
    app._open_week()
    windows = app.main_window, app.update_window, app.week_window
    texts = [text for window in windows for text in captions(window)]
    assert len(texts) > 200 and "Hero" in texts and "Полить кактус" in " ".join(texts)
    assert not cyrillic(texts)
    assert not cyrillic([*menu_texts(app.tray.menu), app.tray.toolTip()])

    app.service.leveled_up.emit(5)
    app.quests.completed.emit(BALANCE.quests[0])
    app.daily.task_done.emit(load_tasks()[0], 12)
    app._show_chest()
    app.reminders.reminded.emit(tr("message.break", time="50 min"))
    app._offer_week(app.weeks.last_week)
    for story in [text for stories in TRIPS.stories.values() for text in stories][:5]:
        app._announce(tx(story))
    assert len(said) >= 10 and not cyrillic(said)
    app.week_window.close()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_hero_fits_the_window_even_on_a_trip(app, language):
    from fox.core.trips import Length

    app._change_language(language)
    app._translate()
    app.focus.start()
    app.trips.start(Length.LONG)
    app._show_chest()
    app.main_window.show()
    QApplication.processEvents()
    hero = app.main_window.hero_tab
    assert hero.width() <= 760 and hero.minimumSizeHint().width() <= 760
    assert hero.minimumSizeHint().height() <= hero.height()
    app.focus.stop()


def test_language_changes_at_once_and_back(app):
    show_all(app)
    window = app.main_window
    window.setCurrentIndex(4)
    size, old = window.size(), window.settings_tab
    app._change_language("ru")
    app._translate()
    assert window.isVisible() and window.currentIndex() == 4 and window.size() == size
    assert window.settings_tab is not old and window.tabText(0) == "Герой"
    assert app.tray.quit_action.text() == "Выход" and app.database.language() == "ru"
    assert app.tray.toolTip().startswith("Лисёнок")
    show_all(app)
    app._change_language("en")
    app._translate()
    QApplication.processEvents()
    show_all(app)
    assert not cyrillic(captions(window)) and app.tray.toolTip().startswith("Fox")
    app.service.observed.emit(app.service.last)  # старые вкладки больше ни на что не отвечают
    app.focus.toggle()
    app.focus.toggle()


def test_language_can_be_changed_on_the_first_screen():
    QApplication.instance() or QApplication([])
    window = ChoiceWindow(KINDS, 1000)
    box = window.language_box
    box.setCurrentIndex(box.findData("en"))
    box.activated.emit(box.currentIndex())
    assert i18n.current() == "en"
    visible = [t for w in window._content.findChildren(QLabel) for t in [w.text()]]
    assert "Fox cub" in visible and not cyrillic(visible)
    window.buttons["panda"].click()
    assert window.species.id == "panda"


def test_old_stories_and_news_follow_the_language(app):
    story = next(iter(TRIPS.stories["fox"]))
    from fox.core.trips import Length, Trip

    app.database.start_trip(Trip(Length.SHORT, 60, 1, story))
    trip = app.database.trip()
    assert trip.story == story and trip.tale == tx(story) != story
    i18n.use("ru")
    assert trip.tale == story

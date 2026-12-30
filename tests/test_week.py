"""Итоги недели: числа, слова, предложение посмотреть и картинка."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sqlite3
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QFileDialog

from fox.core import i18n
from fox.core.balance import load_balance
from fox.core.categories import Category
from fox.core.items import Look
from fox.core.skills import Skill
from fox.core.tracker import Observation, Segment, Status
from fox.core.trips import Length, Trip
from fox.core.week import Week, best_streak, comparison, headline, monday_of
from fox.storage.database import MIGRATIONS, Database
from fox.ui.bubble import CHAT_WIDTH, Offer
from fox.ui.week_card import DARK, LIGHT, Card
from fox.ui.week_window import WeekWindow
from fox.week_service import FREE_FOR, WeekService

BALANCE = load_balance()
MONDAY = date(2026, 12, 21)
TODAY = date(2026, 12, 30)
HOUR = 3600


@pytest.fixture
def qt():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def db():
    database = Database(":memory:")
    database._save_setting("growth_since", "2026-12-01")
    yield database
    database.close()


def add(db, day, hours, category=Category.STUDY, program="secret.exe"):
    start = datetime(day.year, day.month, day.day, 12)
    db.save_segment(Segment(program, category, start, start, hours * HOUR))
    db.reward_activity(BALANCE, day)


class Activity(QObject):
    observed = Signal(object)
    idle = 0
    tracker = SimpleNamespace(flush=lambda: None)


@pytest.fixture
def service(qt, db):
    world = SimpleNamespace(today=TODAY, now=0.0, free=True)
    activity = Activity()
    service = WeekService(
        activity, SimpleNamespace(active=False), db, BALANCE, lambda: world.free,
        today=lambda: world.today, clock=lambda: world.now,
    )
    service.world, service.activity = world, activity
    service.got = []
    service.offered.connect(service.got.append)

    def spend(minutes, category=None, status=Status.COUNTING):
        for _ in range(minutes * 2):
            world.now += 30
            activity.observed.emit(
                Observation(status, "a.exe", category) if category else Observation(Status.SKIPPED)
            )

    service.spend = spend
    return service


# --- числа ------------------------------------------------------------------


def test_numbers_of_the_week(service, db):
    add(db, MONDAY - timedelta(days=3), 2)
    for shift, hours in ((0, 1), (1, 3), (6, 0.5)):
        add(db, MONDAY + timedelta(days=shift), hours)
    add(db, MONDAY, 5, Category.GAMES)
    add(db, MONDAY + timedelta(days=7), 9)  # уже следующая неделя
    quest = BALANCE.quests[0]
    for period in ("2026-12-21", "2026-12-27", "2026-W52", "2026-12-28", "2026-W53", "once"):
        db.complete_quest(quest, period, 1, BALANCE, date(2026, 11, 1))
    week = service.week(MONDAY)
    assert [seconds / HOUR for seconds in week.useful] == [1, 3, 0, 0, 0, 0, 0.5]
    assert week.before == 2 * HOUR and week.finished and week.best == 1
    assert week.skills == {Skill.INTELLECT: 4.5 * BALANCE.gains[Category.STUDY].per_hour}
    assert week.quests == 3 and week.streak == 2 and week.trips == 0 and week.since is None
    days = [db.income(MONDAY + timedelta(days=i)) for i in range(7)]
    assert week.coins == round(sum(sum(day.values()) for day in days)) > 0


def test_trip_counts_on_the_day_it_ends(service, db):
    db.start_trip(Trip(Length.SHORT, 2 * HOUR, 5, "Был в лесу."))
    add(db, MONDAY - timedelta(days=1), 1)
    add(db, MONDAY, 1)
    assert service.week(MONDAY).trips == 1 and service.week(MONDAY - timedelta(days=7)).trips == 0


def test_unknown_is_not_invented(service, db):
    db._save_setting("growth_since", "2026-12-29")
    add(db, MONDAY, 1)
    db._db.execute("DELETE FROM income")
    week = service.week(MONDAY)
    assert (week.skills, week.trips, week.coins, week.before) == (None, None, None, None)
    now = service.week(service.this_week)
    assert now.skills is not None and now.since == date(2026, 12, 29) and not now.finished


def test_best_streak():
    useful = {MONDAY + timedelta(days=shift): 2000 for shift in (-3, -2, -1, 0, 1, 3, 4, 9)}
    assert best_streak(useful, 1800, MONDAY) == 5  # началась ещё на прошлой неделе
    assert best_streak(useful, 1800, MONDAY + timedelta(days=7)) == 1
    assert best_streak(useful, 3600, MONDAY) == 0
    assert best_streak({}, 1800, MONDAY) == 0


def test_old_database_knows_since_when(tmp_path):
    path = tmp_path / "fox.db"
    old = sqlite3.connect(path)
    for script in MIGRATIONS[:8]:
        old.executescript(script)
    old.executescript(
        "PRAGMA user_version = 8;"
        "INSERT INTO trips (length, needed, coins, story, state) VALUES ('short', 1, 1, 'x', 'told');"
    )
    old.commit()
    old.close()
    db = Database(path)
    assert db.growth_since() == date.today() and db.trips_between(date.min, date.max) == 0
    assert db.stories(5) == ["x"] and db.companion()["species"] is None
    db.close()


def test_clearing_history_clears_the_weeks(service, db):
    add(db, MONDAY, 1)
    db.clear_history(TODAY)
    week = service.week(MONDAY)
    assert not week.total and week.skills is None and week.coins is None


# --- слова ------------------------------------------------------------------


def week(*hours, before=None, today=TODAY, **values):
    days = tuple(h * HOUR for h in hours) + (0,) * (7 - len(hours))
    return Week(MONDAY, days, today, before=None if before is None else before * HOUR, **values)


@pytest.mark.parametrize("facts, words, compared", [
    (week(), "Неделя отдыха", ""), (week(before=20), "Неделя отдыха", ""),
    (week(1, before=20), "Спокойная", "неделей раньше было 20 ч"),
    (week(5, 5, before=6), "Вот это неделя", "на 4 ч больше"),
    (week(5, 5, before=10.2), "Хорошая", "столько же"), (week(5, 5), "Хорошая", ""),
    (week(5, before=10, today=MONDAY), "ещё идёт", ""),
])
def test_kind_words(facts, words, compared):
    assert words in headline(facts) and compared in comparison(facts)
    assert bool(compared) == bool(comparison(facts))


# --- предложение ------------------------------------------------------------


def test_offers_once_at_a_good_moment(service, db):
    add(db, MONDAY, 3)
    service.spend(30, Category.STUDY)
    service.spend(30, Category.GAMES)
    assert service.got == []
    service.spend(1)
    service.world.free = False  # полный экран или питомца не видно
    service.spend(10)
    assert service.got == []
    service.world.free = True
    service._focus.active = True
    service.spend(5)
    assert service.got == []
    service._focus.active = False
    service.spend(FREE_FOR // 60 + 1, Category.REST)
    assert service.got == [MONDAY]
    service.spend(60)
    assert service.got == [MONDAY]
    add(db, TODAY, 1)
    service.world.today = TODAY + timedelta(days=5)
    service.spend(5)
    assert service.got == [MONDAY, monday_of(TODAY)]


def test_says_nothing_about_a_week_without_records(service):
    service.spend(10)
    assert service.got == []


def test_offer_opens_only_by_click(qt):
    from fox.ui.bubble import Bubble

    class Pet(QObject):
        moved, hidden, shown = Signal(), Signal(), Signal()
        hidden_by_user = False
        isVisible = staticmethod(lambda: True)
        winId = staticmethod(lambda: 0)

    bubble, opened = Bubble(Pet()), []
    bubble._place = lambda: None
    bubble.say(Offer("Показать?", lambda: opened.append(1)))
    assert not opened
    bubble._next()  # время вышло
    assert not opened
    bubble.say(Offer("Показать?", lambda: opened.append(1)))
    bubble.mousePressEvent(None)
    assert opened == [1] and not bubble.isVisible()
    bubble.close()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_offer_is_short(language):
    i18n.use(language)
    try:
        assert len(i18n.tr("week.offer")) <= 2 * CHAT_WIDTH
    finally:
        i18n.use("ru")


# --- окно и картинка --------------------------------------------------------


def test_card_height_follows_what_is_known(qt):
    full = week(1, 2, skills={Skill.ORDER: 5}, coins=5, trips=1, since=MONDAY)
    sizes = [Card(facts, [Look()], LIGHT).size.height() for facts in (week(), full)]
    assert sizes[0] < sizes[1]
    for facts in (week(), full, week(*[24] * 7, coins=10 ** 7, quests=999)):
        for looks in ([Look()], [Look(), Look()]):
            assert not Card(facts, looks, DARK).image().isNull()


def test_window_turns_saves_and_copies(service, db, monkeypatch, tmp_path):
    add(db, MONDAY - timedelta(days=7), 1)
    add(db, MONDAY, 2)
    window = WeekWindow(service, lambda: [Look()], QApplication.windowIcon())
    window.open()
    assert window.monday == MONDAY and window.earlier_button.isEnabled()
    window.earlier_button.click()
    assert not window.earlier_button.isEnabled()
    window.later_button.click()
    window.later_button.click()
    assert window.monday == service.this_week and not window.later_button.isEnabled()

    path, asked = tmp_path / "неделя.png", []
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *args: asked.append(args[2]) or (str(path), "")
    )
    window.save_button.click()
    image = QImage(str(path))
    assert image.width() == 2 * window.view.width() and image.textKeys() == []
    data = path.read_bytes()
    assert b"secret" not in data and b"tEXt" not in data and b"iTXt" not in data
    assert asked[0].endswith("FoxPet Неделя 2026-12-28.png")
    put = []
    monkeypatch.setattr(QApplication, "clipboard", lambda: SimpleNamespace(setImage=put.append))
    window.copy_button.click()
    assert put[0].size() == image.size() and window.note_label.text()
    window.close()


def test_the_card_has_no_programs_or_paths():
    fields = set(Week.__dataclass_fields__)
    assert fields == {
        "monday", "useful", "today", "before", "skills", "coins", "streak", "quests", "trips", "since",
    }

"""Вкладка настроек и служба учёта: без показа на экране и без чтения настоящих окон."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from datetime import date, datetime, timedelta

import pytest
from PySide6.QtCore import QTime
from PySide6.QtWidgets import QApplication

from fox.activity_service import ActivityService
from fox.core.balance import load_balance
from fox.core.scene import Actor
from fox.core.skills import Skill
from fox.core.categories import Category, IdleMode
from fox.core.trips import load_trips
from fox.core.tracker import Sample, Segment, Status
from fox.focus_service import FocusService
from fox.core.tasks import load_tasks
from fox.daily_service import DailyService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.reminder_service import ReminderService
from fox.storage.database import Database
from fox.trip_service import TripService
from fox.ui.hero_tab import HeroTab
from fox.ui.statistics_tab import DayChart, StatisticsTab, axis_step
from fox.ui.settings_tab import CATEGORY, PROGRAMS, SettingsTab, describe, format_duration


@pytest.fixture(scope="module")
def qt():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def foreground():
    return {"program": "Code.exe"}


@pytest.fixture
def service(qt, db, foreground):
    def sample(is_excluded):
        program = foreground["program"]
        return None if is_excluded(program) else Sample(program, "", 0)

    service = ActivityService(db, load_balance(), sample, idle=lambda: 0)
    yield service
    service.stop()


@pytest.fixture
def tab(service, db):
    reminders = ReminderService(service, None, db, lambda: False)
    return SettingsTab(service, reminders)


def test_edit_rule_is_saved_and_applied(tab, service, db):
    tab._add_rule()
    tab.table.item(0, PROGRAMS).setText("Code")
    combo = tab.table.cellWidget(0, CATEGORY)
    combo.setCurrentIndex(combo.findData("creative"))
    assert (db.rules()[0].programs, db.rules()[0].category) == ("Code", Category.CREATIVE)
    service.tick()
    assert service.last.category is Category.CREATIVE


def test_move_and_remove_rules(tab, db):
    before = db.rules()
    tab.table.selectRow(0)
    tab.rule_buttons["down"].click()
    assert db.rules()[:2] == [before[1], before[0]]
    tab.rule_buttons["remove"].click()
    assert db.rules() == [before[1]] + before[2:]


def test_buttons_without_selection_do_nothing(tab, db):
    before = db.rules()
    for text in ("remove", "up", "down"):
        tab.rule_buttons[text].click()
    assert db.rules() == before


def test_exclusions(tab, service, db):
    for name in ("Code.exe", "code"):
        tab.exclusion_edit.setText(name)
        tab._add_exclusion()
    assert db.exclusions() == ["Code.exe"]
    service.tick()
    assert service.last.status is Status.SKIPPED
    tab.exclusion_list.setCurrentRow(0)
    tab._remove_exclusion()
    assert db.exclusions() == []


def test_limits(tab, service, db):
    tab.limit_spins[IdleMode.VIDEO].setValue(45)
    assert db.idle_limits().video == service.limits.video == 45


def test_reminder_settings(tab, db):
    tab.break_spin.setValue(35)
    tab.summary_time.setTime(QTime(22, 30))
    tab.sound_box.setChecked(False)
    tab.frequency_box.setCurrentIndex(tab.frequency_box.findData("often"))
    tab.remarks_box.setChecked(False)
    saved = db.preferences()
    assert (saved.break_minutes, saved.summary_time, saved.sounds) == (35, "22:30", False)
    assert not saved.remarks and saved.remark_frequency == "often"
    assert not tab.frequency_box.isEnabled()


def test_autostart_box(tab, monkeypatch):
    calls = []
    monkeypatch.setattr("fox.system.autostart.set_enabled", calls.append)
    tab.autostart_box.setChecked(True)
    tab.autostart_box.setChecked(False)
    assert calls == [True, False]


def test_pause_is_shared_and_remembered(tab, service, db):
    service.start()
    tab.pause_box.setChecked(True)
    assert service.paused and db.paused() and not service._timer.isActive()
    service.set_paused(False)
    assert not tab.pause_box.isChecked() and service._timer.isActive()


@pytest.mark.parametrize("answer", [True, False])
def test_clear_history_asks_first(tab, service, monkeypatch, answer):
    service.tick()
    service.tracker._segment.seconds = service.tracker._unsaved = 60
    assert service.today_totals()
    monkeypatch.setattr(tab, "_confirm_clear", lambda: answer)
    tab.clear_button.click()
    assert bool(service.today_totals()) is not answer


def test_format_duration():
    assert [format_duration(s) for s in (59, 60, 3725)] == ["0 мин", "1 мин", "1 ч 2 мин"]


def test_status_shows_program_before_settings_window(service, foreground):
    service.tick()
    foreground["program"] = "secret.exe"
    service.set_exclusions(["secret"])
    service.tick()
    text = describe(service.last, service.last_program)
    assert text == "Последняя программа: Code.exe — Учёба"


def study(seconds):
    now = datetime.now()
    return Segment("a.exe", Category.STUDY, now, now, seconds)


def test_level_up_is_announced_once(service):
    levels = []
    service.leveled_up.connect(levels.append)
    service._save_segment(study(3500))
    assert levels == []
    service._save_segment(study(200))
    service._save_segment(study(200))
    assert levels == [2] and service.hero.level.number == 2


def test_break_grows_health(service, monkeypatch):
    results = iter([False, True])
    monkeypatch.setattr(service._breaks, "update", lambda *args: next(results))
    service.tick()
    assert service.hero.experience[Skill.HEALTH] == 0
    service.tick()
    assert service.hero.experience[Skill.HEALTH] == 15


def test_hero_tab(service, db):
    service._save_segment(study(5400))
    balance = load_balance()
    quests = QuestService(service, db, balance)
    game = GameService(service, quests, db, balance)
    trips = TripService(service, game, db, balance.trips, load_trips())
    focus = FocusService(service, game, balance.focus)
    daily = DailyService(service, quests, game, focus, db, balance, load_tasks())
    tab = HeroTab(service, game, balance, focus, trips, quests, daily, daily.open_chests,
                  lambda: [Actor(game.species.title, game.look)])
    tab.show()
    assert tab.level_label.text() == "Уровень 2"
    assert "Главный навык: интеллект" in tab.level_label.toolTip()
    name, label, bar = tab.skill_rows[Skill.INTELLECT]
    assert (label.text(), bar.share, bar.text()) == ("2", 0.3, "30 / 100") and "30 из 100" in bar.toolTip()
    service._save_segment(study(1800))
    assert bar.share == 0.8  # и 20 за квест «час учёбы»
    assert "полезное время" in tab.coins_label.toolTip()
    assert "×1," in tab.streak_label.text() and "Серия растёт" in tab.streak_label.toolTip()
    before = db.coins()
    assert tab.chest_box.isVisible()
    tab.chest_box.button.click()
    assert db.coins() > before and not tab.chest_box.isVisible()
    assert "сундук" in tab.coins_label.toolTip() and "уже открыт" in tab.coins_label.toolTip()
    tab.close()


def test_statistics_tab_periods(service, db):
    db.save_segment(study(3600))
    old = datetime.now() - timedelta(days=6)
    db.save_segment(Segment("b.exe", Category.GAMES, old, old, 1800))
    tab = StatisticsTab(service)
    tab.show()
    assert "1 ч 0 мин" in tab.total_label.text() and not tab.chart.isVisible()
    tab.period_box.setCurrentIndex(1)
    assert "1 ч 30 мин" in tab.total_label.text() and tab.chart.isVisible()
    assert [d for d, t in tab.chart.days if t] == [old.date(), date.today()]
    assert tab.program_table.rowCount() == 2
    tab.close()


def test_chart_tooltip(qt):
    chart = DayChart()
    chart.resize(chart.LEFT + 200, 200)
    chart.show_days([(date(2026, 12, 24), {}), (date(2026, 12, 25), {Category.STUDY: 3600})])
    assert chart.tooltip_at(10) == ""
    assert chart.tooltip_at(chart.LEFT + 50) == "чт 24.12.2026: 0 мин"
    assert chart.tooltip_at(chart.LEFT + 150) == "пт 25.12.2026: 1 ч 0 мин\nУчёба: 1 ч 0 мин"


@pytest.mark.parametrize("hours, step", [(0, 0.25), (1, 0.25), (1.5, 0.5), (7, 2), (24, 6)])
def test_axis_step(hours, step):
    assert axis_step(hours) == step

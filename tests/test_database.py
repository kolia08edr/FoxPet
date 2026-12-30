from datetime import datetime, timedelta

import sqlite3

import pytest

from fox.core.balance import load_balance
from fox.core.skills import Skill
from fox.core.categories import DEFAULT_RULES, Category, IdleLimits, IdleMode, Rule
from fox.core.tracker import Segment
from fox.storage.database import MIGRATIONS, Database

NOON = datetime(2026, 12, 25, 12)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "данные" / "fox.db"


@pytest.fixture
def db(path):
    database = Database(path)
    yield database
    database.close()


def segment(program="secretapp.exe", category=Category.STUDY, start=NOON, seconds=60.0):
    return Segment(program, category, start, start + timedelta(seconds=seconds), seconds)


def test_new_database_has_default_rules(db):
    assert db.rules() == list(DEFAULT_RULES)
    assert db.idle_limits() == IdleLimits()
    assert db.exclusions() == [] and db.paused() is False


def test_segment_is_updated_not_duplicated(db):
    item = segment()
    db.save_segment(item)
    item.seconds = 90
    db.save_segment(item)
    assert db.totals(NOON.date()) == {Category.STUDY: 90}


def test_totals_are_per_day_and_category(db):
    db.save_segment(segment())
    db.save_segment(segment(category=Category.GAMES, seconds=30))
    db.save_segment(segment(start=NOON - timedelta(days=1)))
    assert db.totals(NOON.date()) == {Category.STUDY: 60, Category.GAMES: 30}


def test_everything_survives_restart(path):
    rules = [Rule("a", "б, в", Category.CREATIVE, IdleMode.READING)]
    db = Database(path)
    db.save_segment(segment())
    db.save_rules(rules)
    db.save_exclusions(["KeePass"])
    db.save_idle_limits(IdleLimits(5, 60, 20))
    db.save_paused(True)
    db.close()
    db = Database(path)
    assert db.totals(NOON.date()) == {Category.STUDY: 60}
    assert (db.rules(), db.exclusions()) == (rules, ["KeePass"])
    assert (db.idle_limits(), db.paused()) == (IdleLimits(5, 60, 20), True)
    db.close()


def test_removed_default_rules_do_not_return(path):
    db = Database(path)
    db.save_rules([])
    db.close()
    db = Database(path)
    assert db.rules() == []
    db.close()


def test_new_rules_are_added_to_an_old_database_once(path):
    own = [Rule("chrome", "Игра", Category.GAMES), Rule("WINWORD", "", Category.ORDER),
           Rule("", "YouTube", Category.REST, IdleMode.VIDEO)]
    db = Database(path)
    db.save_rules(own)
    db.save_segment(segment())
    db._db.executescript("DROP TABLE trips; DROP TABLE souvenirs; DROP TABLE income; DROP TABLE chests; DROP TABLE tasks; DROP TABLE growth")
    db._db.execute("PRAGMA user_version = 5")  # так выглядит база версий 1.1.0 и 1.2.0
    history = db._db.execute("SELECT * FROM activity").fetchall()
    db.close()
    db = Database(path)
    claude, site = Rule("claude", "", Category.STUDY), Rule("", "Claude", Category.STUDY)
    assert db.rules() == [*own, claude, site]
    assert db._db.execute("SELECT * FROM activity").fetchall() == history
    kept = [own[0], Rule("claude", "", Category.REST)]
    db.save_rules(kept)  # одно удалил, другое изменил
    db.close()
    db = Database(path)
    assert db.rules() == kept
    db.close()


def test_clear_history_leaves_no_trace_in_file(db, path):
    db.save_segment(segment())
    assert b"secretapp" in path.read_bytes()
    db.clear_history(NOON.date())
    assert db.totals(NOON.date()) == {}
    assert b"secretapp" not in path.read_bytes()
    assert db.rules() == list(DEFAULT_RULES)
    assert [p.name for p in path.parent.iterdir()] == ["fox.db"]


def test_reward_is_given_once(db):
    balance = load_balance()
    item = segment(seconds=1800)
    db.save_segment(item)
    db.save_segment(segment(category=Category.GAMES, seconds=1800))
    db.reward_activity(balance)
    db.reward_activity(balance)
    assert db.experience() == {Skill.INTELLECT: 30}
    item.seconds = 3600
    db.save_segment(item)
    db.reward_activity(balance)
    assert db.experience() == {Skill.INTELLECT: 60}


def test_experience_survives_history_deletion(db):
    db.save_segment(segment(seconds=3600))
    db.reward_activity(load_balance())
    db.clear_history(NOON.date())
    assert db.experience() == {Skill.INTELLECT: 60}


def test_failed_reward_changes_nothing(db):
    class Broken:
        damage_per_hour = 100
        bonus, hero_levels = load_balance().bonus, load_balance().hero_levels

        def earned_coins(self, category, seconds):
            return 5

        def experience(self, category, seconds):
            if category is Category.STUDY:
                raise RuntimeError
            return Skill.ORDER, 1

    db.save_segment(segment())
    db.save_segment(segment(category=Category.ORDER))
    db.save_segment(segment(category=Category.CREATIVE))
    with pytest.raises(RuntimeError):
        db.reward_activity(Broken())
    assert db.experience() == {} and db.coins() == 0


def test_statistics(db):
    today, before = NOON.date(), NOON.date() - timedelta(days=1)
    db.save_segment(segment("a.exe", seconds=60))
    db.save_segment(segment("b.exe", Category.GAMES, seconds=90))
    db.save_segment(segment("a.exe", start=NOON - timedelta(days=1), seconds=50))
    db.save_segment(segment("old.exe", start=NOON - timedelta(days=9)))
    assert db.daily_totals(before, today) == {
        today: {Category.STUDY: 60, Category.GAMES: 90}, before: {Category.STUDY: 50},
    }
    assert db.top_programs(before, today) == [("a.exe", 110), ("b.exe", 90)]


def test_stage_two_database_is_upgraded_and_rewarded(path):
    path.parent.mkdir()
    old = sqlite3.connect(path)
    old.executescript(MIGRATIONS[0] + "PRAGMA user_version = 1;")
    old.execute("INSERT INTO activity VALUES (1, '2026-12-25', 0, 0, 3600, 'a.exe', 'study')")
    old.commit()
    old.close()
    db = Database(path)
    db.reward_activity(load_balance())
    assert db.totals(NOON.date()) == {Category.STUDY: 3600}
    assert db.experience() == {Skill.INTELLECT: 60}
    assert len(db.rules()) == 3  # только новые: своих в этой базе не было
    db.close()

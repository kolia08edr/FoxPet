"""База SQLite. Хранится только на этом ПК; заголовки окон в неё не попадают."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import fields
from datetime import date
from pathlib import Path

from fox.core.skills import Skill
from fox.core.bosses import Boss, Victory, rare_reward, strike
from fox.core.categories import (
    DEFAULT_RULES, Category, IdleLimits, IdleMode, Rule, missing_rules,
)
from fox.core.quests import Repeat, Streak, period_key
from fox.core.reminders import Preferences
from fox.core.species import FIRST

# Каждый элемент переводит базу на следующую версию (PRAGMA user_version).
MIGRATIONS = [
    """
    CREATE TABLE activity (
        id INTEGER PRIMARY KEY,
        day TEXT NOT NULL,          -- местная дата, ГГГГ-ММ-ДД
        started_at INTEGER NOT NULL,
        ended_at INTEGER NOT NULL,
        seconds REAL NOT NULL,
        program TEXT NOT NULL,
        category TEXT NOT NULL
    );
    CREATE INDEX activity_day ON activity(day);
    CREATE TABLE rules (
        position INTEGER PRIMARY KEY,
        programs TEXT NOT NULL,
        words TEXT NOT NULL,
        category TEXT NOT NULL,
        idle_mode TEXT NOT NULL
    );
    CREATE TABLE exclusions (program TEXT PRIMARY KEY);
    CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """,
    # rewarded — за сколько секунд опыт уже начислен.
    """
    ALTER TABLE activity ADD COLUMN rewarded REAL NOT NULL DEFAULT 0;
    CREATE INDEX activity_unrewarded ON activity(category) WHERE rewarded < seconds;
    CREATE TABLE skills (skill TEXT PRIMARY KEY, experience REAL NOT NULL);
    """,
    """
    CREATE TABLE breaks (id INTEGER PRIMARY KEY, day TEXT NOT NULL);
    CREATE TABLE custom_quests (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        repeat TEXT NOT NULL,
        skill TEXT NOT NULL
    );
    CREATE TABLE quests_done (
        quest TEXT NOT NULL,
        period TEXT NOT NULL,       -- день, неделя или once
        PRIMARY KEY (quest, period)
    );
    """,
    """
    CREATE TABLE wallet (coins REAL NOT NULL);
    INSERT INTO wallet VALUES (0);
    CREATE TABLE inventory (
        item TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        equipped INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE bosses (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        health REAL NOT NULL,
        damage REAL NOT NULL DEFAULT 0,
        defeated INTEGER NOT NULL DEFAULT 0,
        reward TEXT                 -- id вещи, полученной за победу
    );
    """,
    """
    CREATE TABLE achievements (id TEXT PRIMARY KEY, day TEXT NOT NULL);
    """,
    "",  # правила для Word и Claude, см. Database._migrate
]
NEW_RULES = 6  # с этой версией базы они добавляются, и только один раз


def is_new(path):
    """Базы ещё нет, то есть программу запускают впервые."""
    path = Path(path)
    return not path.exists() or not path.stat().st_size


class Database:
    def __init__(self, path, species=None):
        """species — id питомца для новой базы. На готовую базу не влияет."""
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: транзакциями управляем сами, через _transaction.
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.execute("PRAGMA secure_delete = ON")  # удалённое затирается нулями
        self._migrate(species)

    def close(self):
        self._db.close()

    @contextmanager
    def _transaction(self):
        self._db.execute("BEGIN")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def _migrate(self, species):
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            self._db.executescript(f"BEGIN; {script}")
            if number == 1 and species:  # вместе с базой, чтобы выбор не потерялся
                self._save_setting("species", species)
            if number == NEW_RULES and version:
                self._append_rules(missing_rules(self.rules()))
            self._db.execute(f"PRAGMA user_version = {number}")
            self._db.execute("COMMIT")
        if version == 0:
            self.save_rules(DEFAULT_RULES)

    def _append_rules(self, rules):
        for r in rules:
            self._db.execute(
                "INSERT INTO rules SELECT COALESCE(MAX(position) + 1, 0), ?, ?, ?, ? FROM rules",
                (r.programs, r.words, r.category.value, r.idle_mode.value),
            )

    # --- активность -------------------------------------------------------

    def save_segment(self, segment):
        ended = int(segment.end.timestamp())
        if segment.id is None:
            segment.id = self._db.execute(
                "INSERT INTO activity (day, started_at, ended_at, seconds, program, category)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (segment.start.date().isoformat(), int(segment.start.timestamp()), ended,
                 segment.seconds, segment.program, segment.category.value),
            ).lastrowid
        else:
            self._db.execute(
                "UPDATE activity SET ended_at = ?, seconds = ? WHERE id = ?",
                (ended, segment.seconds, segment.id),
            )

    def totals(self, day):
        """{категория: секунды} за день."""
        return self.daily_totals(day, day).get(day, {})

    def daily_totals(self, first, last):
        """{день: {категория: секунды}}; дней без записей в ответе нет."""
        rows = self._db.execute(
            "SELECT day, category, SUM(seconds) FROM activity"
            " WHERE day BETWEEN ? AND ? GROUP BY day, category",
            (first.isoformat(), last.isoformat()),
        )
        result = {}
        for day, category, seconds in rows:
            result.setdefault(date.fromisoformat(day), {})[Category(category)] = seconds
        return result

    def top_programs(self, first, last, limit=10):
        """[(программа, секунды)] от самой долгой."""
        return self._db.execute(
            "SELECT program, SUM(seconds) AS total FROM activity"
            " WHERE day BETWEEN ? AND ? GROUP BY program ORDER BY total DESC LIMIT ?",
            (first.isoformat(), last.isoformat(), limit),
        ).fetchall()

    def clear_history(self, today):
        """Удаляет всю историю безвозвратно. Настройки и прогресс лисёнка остаются."""
        current = [period_key(repeat, today) for repeat in Repeat]
        with self._transaction():
            self._db.execute("DELETE FROM activity")
            self._db.execute("DELETE FROM breaks")
            # Отметки текущих квестов нужны, чтобы не наградить за них второй раз.
            self._db.execute("DELETE FROM quests_done WHERE period NOT IN (?, ?, ?)", current)
        self._db.execute("VACUUM")

    # --- опыт -------------------------------------------------------------

    def experience(self):
        rows = self._db.execute("SELECT skill, experience FROM skills")
        return {Skill(skill): value for skill, value in rows}

    def add_experience(self, skill, amount):
        self._db.execute(
            "INSERT INTO skills VALUES (?, ?)"
            " ON CONFLICT(skill) DO UPDATE SET experience = experience + excluded.experience",
            (skill.value, amount),
        )

    def reward_activity(self, balance):
        """Начисляет опыт и монеты, бьёт боссов за время, которое ещё не оплачено.

        Дважды за одно время не начислит. Возвращает победы над боссами.
        """
        victories = []
        with self._transaction():
            rows = self._db.execute(
                "SELECT category, SUM(seconds - rewarded) FROM activity"
                " WHERE rewarded < seconds GROUP BY category"
            ).fetchall()
            for category, seconds in rows:
                gain = balance.experience(Category(category), seconds)
                if gain:
                    self.add_experience(*gain)
                self.add_coins(balance.earned_coins(Category(category), seconds))
                victories += self._strike_bosses(balance, Category(category), seconds)
            self._db.execute("UPDATE activity SET rewarded = seconds WHERE rewarded < seconds")
        return victories

    # --- монеты и вещи ----------------------------------------------------

    def coins(self):
        return self._db.execute("SELECT coins FROM wallet").fetchone()[0]

    def add_coins(self, amount):
        self._db.execute("UPDATE wallet SET coins = coins + ?", (amount,))

    def inventory(self):
        """{id вещи: надета ли}"""
        rows = self._db.execute("SELECT item, equipped FROM inventory")
        return {item: bool(equipped) for item, equipped in rows}

    def buy(self, item):
        """False, если вещь уже есть или не хватает монет."""
        with self._transaction():
            if item.id in self.inventory() or self.coins() < item.price:
                return False
            self.add_coins(-item.price)
            self._add_item(item)
        return True

    def _add_item(self, item):
        self._db.execute(
            "INSERT INTO inventory (item, kind) VALUES (?, ?)", (item.id, item.kind.value)
        )

    def equip(self, item, equipped):
        with self._transaction():
            self._db.execute("UPDATE inventory SET equipped = 0 WHERE kind = ?", (item.kind.value,))
            self._db.execute(
                "UPDATE inventory SET equipped = ? WHERE item = ?", (int(equipped), item.id)
            )

    # --- питомец ----------------------------------------------------------

    def species(self):
        """id вида. В базах прежних версий его нет: там всегда лиса."""
        return self._setting("species", FIRST)

    def change_species(self, species, price):
        """Меняет питомца и списывает монеты. False, если такой уже есть или монет не хватает."""
        with self._transaction():
            if species == self.species() or self.coins() < price:
                return False
            self.add_coins(-price)
            self._save_setting("species", species)
        return True

    # --- боссы ------------------------------------------------------------

    def bosses(self):
        rows = self._db.execute(
            "SELECT id, title, category, health, damage, defeated, reward FROM bosses ORDER BY id"
        )
        return [
            Boss(number, title, Category(category), health, damage, bool(defeated), reward)
            for number, title, category, health, damage, defeated, reward in rows
        ]

    def add_boss(self, title, category, health):
        self._db.execute(
            "INSERT INTO bosses (title, category, health) VALUES (?, ?, ?)",
            (title, category.value, health),
        )

    def remove_boss(self, number):
        self._db.execute("DELETE FROM bosses WHERE id = ?", (number,))

    def victories(self, items):
        """Сколько боссов побеждено за всё время, включая удалённых из списка.

        Раньше победы не считались. Прошлые узнаём по боссам в списке и по редким вещам:
        их дают только за победу, по одной.
        """
        count = self._setting("victories", None)
        if count is None:
            defeated = [boss for boss in self.bosses() if boss.defeated]
            known = {boss.reward for boss in defeated}
            owned = self.inventory()
            lost = [item for item in items if item.rare and item.id in owned and item.id not in known]
            count = len(defeated) + len(lost)
            self._save_setting("victories", count)
        return count

    # --- достижения и подарки ---------------------------------------------

    def earned(self):
        """id полученных достижений."""
        return {row[0] for row in self._db.execute("SELECT id FROM achievements")}

    def add_achievements(self, items, day, news):
        """Записывает достижения вместе с монетами и сообщением о них."""
        with self._transaction():
            for item in items:
                self._db.execute(
                    "INSERT INTO achievements VALUES (?, ?)", (item.id, day.isoformat())
                )
                self.add_coins(item.coins)
            self.save_news(self.news() + [news])

    def give(self, item, news):
        """Дарит вещь и сразу надевает её."""
        with self._transaction():
            self._db.execute("UPDATE inventory SET equipped = 0 WHERE kind = ?", (item.kind.value,))
            self._add_item(item)
            self._db.execute("UPDATE inventory SET equipped = 1 WHERE item = ?", (item.id,))
            self.save_news(self.news() + [news])

    def news(self):
        """Сообщения о наградах, которые лисёнок ещё не показал."""
        return self._setting("news", [])

    def save_news(self, news):
        self._save_setting("news", news)

    # --- удары по боссам --------------------------------------------------

    def _strike_bosses(self, balance, category, seconds):
        victories = []
        damage = balance.damage_per_hour * seconds / 3600
        for boss in strike(self.bosses(), category, damage):
            item = None
            if boss.defeated:
                # До выдачи вещи: по вещам считаются победы, одержанные до обновления.
                self._save_setting("victories", self.victories(balance.items) + 1)
                item = rare_reward(balance.items, self.inventory())
                if item:
                    self._add_item(item)
                self.add_coins(balance.coins.boss)
                victories.append(Victory(boss, item.title if item else None, balance.coins.boss))
            self._db.execute(
                "UPDATE bosses SET damage = ?, defeated = ?, reward = ? WHERE id = ?",
                (boss.damage, int(boss.defeated), item.id if item else None, boss.id),
            )
        return victories

    # --- перерывы и квесты ------------------------------------------------

    def add_break(self, day, skill, experience):
        with self._transaction():
            self._save_setting("breaks_total", self.breaks_total() + 1)
            self._db.execute("INSERT INTO breaks (day) VALUES (?)", (day.isoformat(),))
            self.add_experience(skill, experience)

    def breaks_total(self):
        """Засчитанные перерывы за всё время: удаление истории счёт не сбрасывает.

        Перерывы, сделанные до появления счётчика, берём из истории.
        """
        total = self._setting("breaks_total", None)
        if total is None:
            total = self._db.execute("SELECT COUNT(*) FROM breaks").fetchone()[0]
            self._save_setting("breaks_total", total)
        return total

    def complete_focus(self, coins, counts):
        """Бонус за полную фокус-сессию. counts — идёт ли она в счёт достижений."""
        with self._transaction():
            self.add_coins(coins)
            if counts:
                self._save_setting("focus_sessions", self.focus_sessions() + 1)

    def focus_sessions(self):
        """Полные фокус-сессии с тех пор, как их начали считать."""
        return self._setting("focus_sessions", 0)

    def breaks(self, first, last):
        return self._db.execute(
            "SELECT COUNT(*) FROM breaks WHERE day BETWEEN ? AND ?",
            (first.isoformat(), last.isoformat()),
        ).fetchone()[0]

    def custom_quests(self):
        """[(номер, название, Repeat, Skill)]"""
        rows = self._db.execute("SELECT id, title, repeat, skill FROM custom_quests ORDER BY id")
        return [(number, title, Repeat(r), Skill(s)) for number, title, r, s in rows]

    def add_custom_quest(self, title, repeat, skill):
        self._db.execute(
            "INSERT INTO custom_quests (title, repeat, skill) VALUES (?, ?, ?)",
            (title, repeat.value, skill.value),
        )

    def remove_custom_quest(self, number):
        self._db.execute("DELETE FROM custom_quests WHERE id = ?", (number,))

    def quests_done(self, period):
        rows = self._db.execute("SELECT quest FROM quests_done WHERE period = ?", (period,))
        return {quest for (quest,) in rows}

    def complete_quest(self, quest, period, coins):
        """Отмечает квест, даёт опыт и монеты. False, если в этом периоде он уже выполнен."""
        with self._transaction():
            added = self._db.execute(
                "INSERT OR IGNORE INTO quests_done VALUES (?, ?)", (quest.id, period)
            ).rowcount
            if added:
                self.add_experience(quest.skill, quest.experience)
                self.add_coins(coins)
        return bool(added)

    def streak(self, today):
        data = self._setting("streak", None)
        if data is None:
            streak = Streak(since=today)
            self.save_streak(streak)
            return streak
        last = date.fromisoformat(data["last"]) if data["last"] else None
        return Streak(date.fromisoformat(data["since"]), data["count"], data["best"], last)

    def save_streak(self, streak):
        self._save_setting("streak", {
            "since": streak.since.isoformat(), "count": streak.count, "best": streak.best,
            "last": streak.last.isoformat() if streak.last else None,
        })

    # --- настройки --------------------------------------------------------

    def preferences(self):
        saved = self._setting("preferences", {})
        # База могла побывать в более новой версии, где настроек больше.
        known = {field.name for field in fields(Preferences)}
        return Preferences(**{name: value for name, value in saved.items() if name in known})

    def save_preferences(self, preferences):
        self._save_setting("preferences", vars(preferences))

    def summary_day(self):
        """День, за который итог уже показан."""
        value = self._setting("summary_day", None)
        return date.fromisoformat(value) if value else None

    def save_summary_day(self, day):
        self._save_setting("summary_day", day.isoformat())

    def stretch_day(self):
        """День, когда лисёнок потягивался в прошлый раз."""
        value = self._setting("stretch_day", None)
        return date.fromisoformat(value) if value else None

    def save_stretch_day(self, day):
        self._save_setting("stretch_day", day.isoformat())

    def remarks_state(self):
        """Что и когда лисёнок уже говорил. Программ и заголовков окон здесь нет."""
        return self._setting("remarks_state", {})

    def save_remarks_state(self, state):
        self._save_setting("remarks_state", state)

    def rules(self):
        rows = self._db.execute(
            "SELECT programs, words, category, idle_mode FROM rules ORDER BY position"
        )
        return [Rule(p, w, Category(c), IdleMode(m)) for p, w, c, m in rows]

    def save_rules(self, rules):
        with self._transaction():
            self._db.execute("DELETE FROM rules")
            self._db.executemany(
                "INSERT INTO rules VALUES (?, ?, ?, ?, ?)",
                [(i, r.programs, r.words, r.category.value, r.idle_mode.value)
                 for i, r in enumerate(rules)],
            )

    def exclusions(self):
        return [p for (p,) in self._db.execute("SELECT program FROM exclusions ORDER BY program")]

    def save_exclusions(self, programs):
        with self._transaction():
            self._db.execute("DELETE FROM exclusions")
            self._db.executemany(
                "INSERT OR IGNORE INTO exclusions VALUES (?)", [(p,) for p in programs]
            )

    def idle_limits(self):
        return IdleLimits(**self._setting("idle_limits", {}))

    def save_idle_limits(self, limits):
        self._save_setting("idle_limits", vars(limits))

    def paused(self):
        return self._setting("paused", False)

    def save_paused(self, paused):
        self._save_setting("paused", paused)

    def _setting(self, key, default):
        row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def _save_setting(self, key, value):
        self._db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, json.dumps(value)))

"""База SQLite. Хранится только на этом ПК; заголовки окон в неё не попадают."""

import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import fields
from datetime import date, timedelta
from pathlib import Path

from fox.core.skills import Skill
from fox.core.bosses import Boss, Victory, rare_reward, strike
from fox.core.income import Source
from fox.core.categories import (
    Category, IdleLimits, IdleMode, Rule, default_rules, missing_rules,
)
from fox.core.hero import Hero
from fox.core.i18n import BASE
from fox.core.quests import Repeat, Streak, period_key
from fox.core.reminders import Preferences
from fox.core.species import FIRST
from fox.core.styles import DEFAULT, known
from fox.core.trips import Length, Trip, TripState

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
    """
    CREATE TABLE trips (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        length TEXT NOT NULL,
        needed REAL NOT NULL,       -- секунд полезного времени
        coins REAL NOT NULL,
        story TEXT NOT NULL,
        souvenir TEXT,
        done REAL NOT NULL DEFAULT 0,
        state TEXT NOT NULL DEFAULT 'away'  -- away, back, told
    );
    CREATE UNIQUE INDEX trips_away ON trips(state) WHERE state = 'away';  -- поход один
    CREATE TABLE souvenirs (id TEXT PRIMARY KEY, number INTEGER NOT NULL);
    """,
    """
    CREATE TABLE income (           -- сколько монет и откуда получено за день
        day TEXT NOT NULL,
        source TEXT NOT NULL,
        coins REAL NOT NULL,
        number INTEGER NOT NULL,    -- сколько раз начисляли
        PRIMARY KEY (day, source)
    );
    CREATE TABLE chests (day TEXT PRIMARY KEY, coins REAL NOT NULL, opened INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE tasks (
        day TEXT PRIMARY KEY,
        task TEXT NOT NULL,
        skipped TEXT,               -- задание, которое заменили
        done INTEGER NOT NULL DEFAULT 0
    );
    """,
    """
    CREATE TABLE growth (           -- сколько опыта получено за день
        day TEXT NOT NULL,
        skill TEXT NOT NULL,
        experience REAL NOT NULL,
        PRIMARY KEY (day, skill)
    );
    ALTER TABLE trips ADD COLUMN day TEXT;  -- когда вернулся; о прежних походах это неизвестно
    """,
]
NEW_RULES = 6  # с этой версией базы они добавляются, и только один раз
GROWTH = 9  # с этой версии известно, когда рос опыт и возвращались из походов


def is_new(path):
    """Базы ещё нет, то есть программу запускают впервые."""
    path = Path(path)
    return not path.exists() or not path.stat().st_size


def stored_language(path):
    """Язык из базы, ничего в ней не меняя. None, если базы нет.

    До версии 1.6.0 программа была только на русском, и у прежних пользователей он остаётся.
    """
    if is_new(path):
        return None
    try:
        with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as db:
            row = db.execute("SELECT value FROM settings WHERE key = 'language'").fetchone()
        return json.loads(row[0]) if row else BASE
    except (sqlite3.Error, ValueError):
        return BASE


class Database:
    def __init__(self, path, species=None, language=None):
        """species и language — питомец и язык для новой базы. На готовую не влияют."""
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        # isolation_level=None: транзакциями управляем сами, через _transaction.
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.execute("PRAGMA secure_delete = ON")  # удалённое затирается нулями
        self._migrate(species, language)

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

    def _migrate(self, species, language):
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            self._db.executescript(f"BEGIN; {script}")
            if number == 1 and species:  # вместе с базой, чтобы выбор не потерялся
                self._save_setting("species", species)
            if number == 1 and language:
                self._save_setting("language", language)
            if number == NEW_RULES and version:
                self._append_rules(missing_rules(self.rules()))
            if number == GROWTH:
                self._save_setting("growth_since", date.today().isoformat())
            self._db.execute(f"PRAGMA user_version = {number}")
            self._db.execute("COMMIT")
        if version == 0:
            self.save_rules(default_rules(self.language()))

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
            self._db.execute("DELETE FROM growth")
            self._db.execute("UPDATE trips SET day = NULL")
            self._save_setting("growth_since", today.isoformat())
            # Сегодняшние монеты нужны для дневных пределов, а закрытый сундук нужен только сегодня.
            self._db.execute("DELETE FROM income WHERE day < ?", (today.isoformat(),))
            self._db.execute("DELETE FROM chests WHERE opened AND day < ?", (today.isoformat(),))
            # Отметки текущих квестов нужны, чтобы не наградить за них второй раз.
            self._db.execute("DELETE FROM quests_done WHERE period NOT IN (?, ?, ?)", current)
        self._db.execute("VACUUM")

    # --- опыт -------------------------------------------------------------

    def experience(self):
        rows = self._db.execute("SELECT skill, experience FROM skills")
        return {Skill(skill): value for skill, value in rows}

    def add_experience(self, skill, amount, day):
        """Вызывается внутри транзакции."""
        self._db.execute(
            "INSERT INTO skills VALUES (?, ?)"
            " ON CONFLICT(skill) DO UPDATE SET experience = experience + excluded.experience",
            (skill.value, amount),
        )
        self._db.execute(
            "INSERT INTO growth VALUES (?, ?, ?) ON CONFLICT(day, skill)"
            " DO UPDATE SET experience = experience + excluded.experience",
            (day.isoformat(), skill.value, amount),
        )

    @contextmanager
    def _growth(self, balance, day):
        """Транзакция, в которой растёт опыт: монеты за новый уровень начислятся вместе с ним."""
        with self._transaction():
            before = Hero(self.experience(), balance).level.number
            yield
            gained = Hero(self.experience(), balance).level.number - before
            if gained > 0:
                self.earn(Source.LEVEL, balance.coins.per_level * gained, day)

    def reward_activity(self, balance, day=None):
        """Начисляет опыт и монеты, бьёт боссов и двигает поход за ещё не оплаченное время.

        Дважды за одно время не начислит. Возвращает победы над боссами.
        """
        victories, useful, coins, day = [], 0.0, 0.0, day or date.today()
        with self._growth(balance, day):
            rows = self._db.execute(
                "SELECT category, SUM(seconds - rewarded) FROM activity"
                " WHERE rewarded < seconds GROUP BY category"
            ).fetchall()
            for category, seconds in rows:
                gain = balance.experience(Category(category), seconds)
                if gain:
                    self.add_experience(*gain, day)
                    useful += seconds
                coins += balance.earned_coins(Category(category), seconds)
                victories += self._strike_bosses(balance, Category(category), seconds, day)
            self._db.execute("UPDATE activity SET rewarded = seconds WHERE rewarded < seconds")
            if useful:
                self.earn(Source.USEFUL, coins * self.factor(balance.bonus, day), day)
                self._advance_trip(useful, day)
        return victories

    # --- итоги недели -----------------------------------------------------

    def growth_since(self):
        """С какого дня известны рост навыков и даты походов."""
        return date.fromisoformat(self._setting("growth_since", date.today().isoformat()))

    def growth(self, first, last):
        """{Skill: опыт} за эти дни."""
        rows = self._db.execute(
            "SELECT skill, SUM(experience) FROM growth WHERE day BETWEEN ? AND ? GROUP BY skill",
            (first.isoformat(), last.isoformat()),
        )
        return {Skill(skill): amount for skill, amount in rows}

    def income_between(self, first, last):
        """Монеты за эти дни или None, если записей нет: до версии 1.5.0 их не вели."""
        return self._db.execute(
            "SELECT SUM(coins) FROM income WHERE day BETWEEN ? AND ?",
            (first.isoformat(), last.isoformat()),
        ).fetchone()[0]

    def trips_between(self, first, last):
        return self._db.execute(
            "SELECT COUNT(*) FROM trips WHERE day BETWEEN ? AND ?",
            (first.isoformat(), last.isoformat()),
        ).fetchone()[0]

    def quests_between(self, monday):
        """Сколько квестов выполнено за неделю. У разовых квестов день не записан."""
        days = [period_key(Repeat.DAY, monday + timedelta(days=i)) for i in range(7)]
        return self._db.execute(
            f"SELECT COUNT(*) FROM quests_done WHERE period IN ({', '.join('?' * 8)})",
            (*days, period_key(Repeat.WEEK, monday)),
        ).fetchone()[0]

    def first_day(self):
        """Самый ранний день истории или None."""
        day = self._db.execute("SELECT MIN(day) FROM activity").fetchone()[0]
        return date.fromisoformat(day) if day else None

    def offered_week(self):
        """Понедельник недели, итоги которой уже предлагали посмотреть."""
        value = self._setting("offered_week", None)
        return date.fromisoformat(value) if value else None

    def save_offered_week(self, monday):
        self._save_setting("offered_week", monday.isoformat())

    # --- походы -----------------------------------------------------------

    def trip(self):
        """Последний поход или None."""
        row = self._db.execute(
            "SELECT length, needed, coins, story, souvenir, done, state, id FROM trips"
            " ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        return Trip(Length(row[0]), *row[1:6], TripState(row[6]), row[7])

    def start_trip(self, trip):
        """False, если питомец уже в походе."""
        with self._transaction():
            if self.away():
                return False
            self._db.execute(
                "INSERT INTO trips (length, needed, coins, story, souvenir) VALUES (?, ?, ?, ?, ?)",
                (trip.length.value, trip.needed, trip.coins, trip.story, trip.souvenir),
            )
        return True

    def cancel_trip(self):
        """Поход прерван: ни добычи, ни следа. False, если он уже закончился."""
        return bool(self._db.execute("DELETE FROM trips WHERE state = 'away'").rowcount)

    def save_told(self, trip):
        self._db.execute("UPDATE trips SET state = 'told' WHERE id = ? AND state = 'back'", (trip.id,))

    def stories(self, limit):
        """Последние истории, сначала новые."""
        rows = self._db.execute("SELECT story FROM trips ORDER BY id DESC LIMIT ?", (limit,))
        return [story for (story,) in rows]

    def souvenirs(self):
        """{id: сколько штук}"""
        return dict(self._db.execute("SELECT id, number FROM souvenirs"))

    def away(self):
        """Есть ли незаконченный поход."""
        return self._db.execute("SELECT 1 FROM trips WHERE state = 'away'").fetchone() is not None

    def _advance_trip(self, seconds, day):
        """Внутри общей транзакции: и время, и добыча засчитываются ровно один раз."""
        self._db.execute(
            "UPDATE trips SET done = MIN(done + ?, needed) WHERE state = 'away'", (seconds,)
        )
        row = self._db.execute(
            "SELECT coins, souvenir FROM trips WHERE state = 'away' AND done >= needed"
        ).fetchone()
        if row is None:
            return
        self._db.execute(
            "UPDATE trips SET state = 'back', day = ? WHERE state = 'away'", (day.isoformat(),)
        )
        self.earn(Source.TRIP, row[0], day)
        if row[1]:
            self._db.execute(
                "INSERT INTO souvenirs VALUES (?, 1)"
                " ON CONFLICT(id) DO UPDATE SET number = number + 1", (row[1],)
            )

    # --- монеты и вещи ----------------------------------------------------

    def coins(self):
        return self._db.execute("SELECT coins FROM wallet").fetchone()[0]

    def add_coins(self, amount):
        self._db.execute("UPDATE wallet SET coins = coins + ?", (amount,))

    def earn(self, source, amount, day):
        """Начисляет монеты и записывает, откуда они. Вызывается внутри транзакции."""
        self.add_coins(amount)
        self._db.execute(
            "INSERT INTO income VALUES (?, ?, ?, 1) ON CONFLICT(day, source)"
            " DO UPDATE SET coins = coins + excluded.coins, number = number + 1",
            (day.isoformat(), source.value, amount),
        )

    def income(self, day):
        """{Source: монеты} за день."""
        rows = self._db.execute(
            "SELECT source, coins FROM income WHERE day = ?", (day.isoformat(),)
        )
        return {Source(source): coins for source, coins in rows}

    def income_numbers(self, day):
        """{источник: сколько раз за день из него начисляли}"""
        return dict(self._db.execute(
            "SELECT source, number FROM income WHERE day = ?", (day.isoformat(),)
        ))

    def factor(self, bonus, day):
        """Множитель серии на этот день."""
        return bonus.factor(self.streak(day).current(day))

    # --- сундук, задание дня и находки ------------------------------------

    def chests(self):
        """[(день, монеты)] ещё не открытых сундуков."""
        return self._db.execute("SELECT day, coins FROM chests WHERE NOT opened ORDER BY day").fetchall()

    def has_chest(self, day):
        """Выдан ли сундук за этот день, даже если уже открыт."""
        return self._db.execute(
            "SELECT 1 FROM chests WHERE day = ?", (day.isoformat(),)
        ).fetchone() is not None

    def add_chest(self, day, coins):
        """False, если сундук за этот день уже был."""
        return bool(self._db.execute(
            "INSERT OR IGNORE INTO chests (day, coins) VALUES (?, ?)", (day.isoformat(), coins)
        ).rowcount)

    def open_chests(self, day):
        """Открывает все ждущие сундуки. Возвращает, сколько в них было монет."""
        with self._transaction():
            coins = sum(coins for _, coins in self.chests())
            if coins:
                self._db.execute("UPDATE chests SET opened = 1 WHERE NOT opened")
                self.earn(Source.CHEST, coins, day)
        return coins

    def task(self, day):
        """(id задания, id заменённого или None, выполнено ли) или None."""
        row = self._db.execute(
            "SELECT task, skipped, done FROM tasks WHERE day = ?", (day.isoformat(),)
        ).fetchone()
        return (row[0], row[1], bool(row[2])) if row else None

    def add_task(self, day, task):
        self._db.execute(
            "INSERT OR IGNORE INTO tasks (day, task) VALUES (?, ?)", (day.isoformat(), task)
        )

    def swap_task(self, day, task):
        """Меняет задание, которого больше нет в файле."""
        self._db.execute(
            "UPDATE tasks SET task = ? WHERE day = ? AND NOT done", (task, day.isoformat())
        )

    def replace_task(self, day, task):
        """False, если сегодня его уже меняли или выполнили."""
        return bool(self._db.execute(
            "UPDATE tasks SET skipped = task, task = ?"
            " WHERE day = ? AND skipped IS NULL AND NOT done", (task, day.isoformat())
        ).rowcount)

    def recent_tasks(self, day, days):
        """id заданий этого дня и days дней до него, вместе с заменёнными."""
        rows = self._db.execute(
            "SELECT task, skipped FROM tasks WHERE day <= ? ORDER BY day DESC LIMIT ?",
            (day.isoformat(), days + 1),
        )
        return {task for row in rows for task in row if task}

    def finish_task(self, day, coins, today):
        """Отмечает задание за day выполненным и начисляет монеты. False, если уже начислены."""
        with self._transaction():
            done = self._db.execute(
                "UPDATE tasks SET done = 1 WHERE day = ? AND NOT done", (day.isoformat(),)
            ).rowcount
            if done:
                self.earn(Source.TASK, coins, today)
        return bool(done)

    def find_left(self, day, rule):
        """Сколько монет ещё можно найти сегодня."""
        return max(rule.coins_per_day - self.income(day).get(Source.FIND, 0), 0)

    def pay_find(self, day, coins, rule):
        """Начисляет находку в пределах дня. Возвращает, сколько вышло."""
        with self._transaction():
            coins = min(coins, self.find_left(day, rule))
            if coins:
                self.earn(Source.FIND, coins, day)
        return coins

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
        """Меняет питомца и списывает монеты.

        False, если такой уже есть, монет не хватает или питомец в походе.
        """
        with self._transaction():
            taken = species in (self.species(), self.companion()["species"])
            if taken or self.coins() < price or self.away():
                return False
            self.add_coins(-price)
            self._save_setting("species", species)
        return True

    def companion(self):
        """Второй питомец: {species: id или None, hidden: кто скрыт, lead: кто сейчас за старшего}.

        hidden и lead — "main" или "second", hidden бывает и None. Второй, появившись, остаётся
        навсегда, его можно только скрыть: поэтому бесплатный выбор бывает один раз.
        """
        return {"species": None, "hidden": None, "lead": "main"} | self._setting("companion", {})

    def save_companion(self, **changes):
        self._save_setting("companion", self.companion() | changes)

    def choose_companion(self, species, price):
        """Первый выбор бесплатный, дальше — смена за price. False, если нельзя."""
        with self._transaction():
            now = self.companion()["species"]
            if species in (self.species(), now) or self.away():
                return False
            if now is not None:
                if self.coins() < price:
                    return False
                self.add_coins(-price)
            self.save_companion(species=species)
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

    def add_achievements(self, items, day):
        """Записывает достижения вместе с монетами и сообщением о них."""
        with self._transaction():
            for item in items:
                self._db.execute(
                    "INSERT INTO achievements VALUES (?, ?)", (item.id, day.isoformat())
                )
                self.earn(Source.ACHIEVEMENT, item.coins, day)
            self.save_news(self.news() + [{"achievements": [item.id for item in items]}])

    def give(self, item):
        """Дарит вещь и сразу надевает её."""
        with self._transaction():
            self._db.execute("UPDATE inventory SET equipped = 0 WHERE kind = ?", (item.kind.value,))
            self._add_item(item)
            self._db.execute("UPDATE inventory SET equipped = 1 WHERE item = ?", (item.id,))
            self.save_news(self.news() + [{"gift": item.id}])

    def news(self):
        """Награды, о которых питомец ещё не сказал: {"achievements": [id]} или {"gift": id}.

        До версии 1.6.0 здесь лежали готовые сообщения на русском.
        """
        return self._setting("news", [])

    def save_news(self, news):
        self._save_setting("news", news)

    # --- удары по боссам --------------------------------------------------

    def _strike_bosses(self, balance, category, seconds, day):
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
                self.earn(Source.BOSS, balance.coins.boss, day)
                victories.append(Victory(boss, item.title if item else None, balance.coins.boss))
            self._db.execute(
                "UPDATE bosses SET damage = ?, defeated = ?, reward = ? WHERE id = ?",
                (boss.damage, int(boss.defeated), item.id if item else None, boss.id),
            )
        return victories

    # --- перерывы и квесты ------------------------------------------------

    def add_break(self, day, skill, experience, balance):
        with self._growth(balance, day):
            self._save_setting("breaks_total", self.breaks_total() + 1)
            self._db.execute("INSERT INTO breaks (day) VALUES (?)", (day.isoformat(),))
            self.add_experience(skill, experience, day)

    def breaks_total(self):
        """Засчитанные перерывы за всё время: удаление истории счёт не сбрасывает.

        Перерывы, сделанные до появления счётчика, берём из истории.
        """
        total = self._setting("breaks_total", None)
        if total is None:
            total = self._db.execute("SELECT COUNT(*) FROM breaks").fetchone()[0]
            self._save_setting("breaks_total", total)
        return total

    def complete_focus(self, coins, counts, day):
        """Бонус за полную фокус-сессию. counts — идёт ли она в счёт достижений."""
        with self._transaction():
            self.earn(Source.FOCUS, coins, day)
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

    def complete_quest(self, quest, period, coins, balance, day):
        """Отмечает квест, даёт опыт и монеты. False, если в этом периоде он уже выполнен.

        Свой квест можно создать и сразу закрыть, поэтому награда за них ограничена в день.
        """
        source = Source.CUSTOM if quest.manual else Source.QUEST
        with self._growth(balance, day):
            added = self._db.execute(
                "INSERT OR IGNORE INTO quests_done VALUES (?, ?)", (quest.id, period)
            ).rowcount
            if quest.manual:
                coins = min(coins, max(balance.custom_coins - self.income(day).get(source, 0), 0))
                if self.income_numbers(day).get(source.value, 0) >= balance.custom_rewarded:
                    return bool(added)
            if added:
                self.add_experience(quest.skill, quest.experience, day)
                self.earn(source, coins, day)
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

    def language(self):
        return self._setting("language", BASE)

    def save_language(self, language):
        self._save_setting("language", language)

    def style(self):
        return known(self._setting("style", DEFAULT))

    def save_style(self, style):
        self._save_setting("style", style)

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

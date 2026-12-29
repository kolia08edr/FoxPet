"""Задание дня: каждый день новое, из config/tasks.toml. Без Qt и базы."""

import random
import tomllib
from dataclasses import dataclass
from pathlib import Path

from fox.core.text import format_duration
from fox.paths import CONFIG_DIR

TASKS_PATH = CONFIG_DIR / "tasks.toml"
RECENT_DAYS = 7  # задания последних дней не повторяются
MIN_TASKS = 2 * (RECENT_DAYS + 1)  # в день уходит до двух: само задание и то, что заменили
TIMED = {"useful": "полезное время", "study": "учёба", "creative": "творчество", "order": "порядок"}
COUNTED = {
    "breaks": "перерывы", "focus": "фокус-сессии", "quests": "квесты", "chest": "сундук",
    "finds": "монетки",
}


class TasksError(ValueError):
    """В файле заданий ошибка; текст понятен пользователю."""


@dataclass(frozen=True)
class Task:
    id: str
    title: str
    goals: tuple  # ((что, сколько), ...); время — в минутах

    def parts(self, facts):
        """[(что, сделано, нужно)]: секунды или штуки, сделано — не больше нужного."""
        result = []
        for name, amount in self.goals:
            needed = amount * 60 if name in TIMED else amount
            result.append((name, min(facts.get(name, 0), needed), needed))
        return result

    def done(self, facts):
        return all(ready >= needed for _, ready, needed in self.parts(facts))

    def share(self, facts):
        """Какая часть сделана, от 0 до 1."""
        parts = self.parts(facts)
        return sum(ready / needed for _, ready, needed in parts) / len(parts)


def progress_text(task, facts):
    """«20 мин из 45 мин» или «учёба 20 мин из 25 мин, перерывы 0 из 1»"""
    parts = task.parts(facts)
    texts = []
    for name, ready, needed in parts:
        amount = (
            f"{format_duration(ready)} из {format_duration(needed)}" if name in TIMED
            else f"{ready:g} из {needed:g}"
        )
        texts.append(f"{(TIMED | COUNTED)[name]} {amount}" if len(parts) > 1 else amount)
    return ", ".join(texts)


def choose(tasks, recent, facts, off=(), rng=random):
    """Новое задание: не из недавних, ещё не выполненное и без выключенного в balance.toml.

    recent — id от новых к старым. None, если выбрать не из чего.
    """
    able = [task for task in tasks if not any(name in off for name, _ in task.goals)]
    fresh = [task for task in able if task.id not in recent and not task.done(facts)]
    return rng.choice(fresh) if fresh else None


def load_tasks(path=TASKS_PATH):
    try:
        data = tomllib.loads(Path(path).read_text(encoding="utf-8-sig"))
        tasks = tuple(_task(item) for item in data["tasks"])
        if len({task.id for task in tasks}) < len(tasks):
            raise ValueError("у двух заданий одинаковый id")
        if len(tasks) < MIN_TASKS:
            raise ValueError(f"нужно хотя бы {MIN_TASKS} заданий, чтобы они не повторялись")
    except KeyError as error:
        raise TasksError(f"не хватает раздела или поля {error}") from error
    except (OSError, ValueError, TypeError, AttributeError) as error:
        raise TasksError(str(error)) from error
    return tasks


def _task(data):
    title, goals = str(data["title"]), data["goals"]
    if not isinstance(goals, dict) or not goals:
        raise ValueError(f"у задания «{title}» нет goals")
    for name, amount in goals.items():
        if name not in TIMED | COUNTED:
            raise ValueError(f"у задания «{title}» незнакомая цель {name}")
        if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount <= 0:
            raise ValueError(f"у задания «{title}» {name} должно быть больше нуля")
    return Task(str(data["id"]), title, tuple(goals.items()))

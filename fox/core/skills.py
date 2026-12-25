"""Навыки лисёнка."""

from enum import Enum


class Skill(str, Enum):
    INTELLECT = "intellect"
    CREATIVITY = "creativity"
    ORDER = "order"
    HEALTH = "health"


SKILL_NAMES = {
    Skill.INTELLECT: "Интеллект",
    Skill.CREATIVITY: "Творчество",
    Skill.ORDER: "Порядок",
    Skill.HEALTH: "Здоровье",
}

"""Навыки лисёнка."""

from enum import Enum

from fox.core.i18n import tr


class Skill(str, Enum):
    INTELLECT = "intellect"
    CREATIVITY = "creativity"
    ORDER = "order"
    HEALTH = "health"


def skill_name(skill):
    return tr(f"skill.{skill.value}")

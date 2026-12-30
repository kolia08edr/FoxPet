"""Проверки чисел из файлов config."""

from fox.core.i18n import tr


def check_range(section, name, value):
    """Промежуток {from, to}."""
    if not isinstance(value, dict) or set(value) != {"from", "to"}:
        raise ValueError(tr("error.from_to", section=section, name=name))
    if value["from"] > value["to"]:
        raise ValueError(tr("error.from_above", section=section, name=name))


def check_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        raise ValueError(tr("error.not_number", value=repr(value)))
    return value

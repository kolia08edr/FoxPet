"""Когда питомцу вздремнуть: днём изредка и ненадолго, ночью часто и подолгу. Без Qt и Windows."""

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class SleepRule:
    """Каждое поле — { from, to } в минутах, точное число каждый раз случайное."""

    day_pause_minutes: dict  # сколько бодрствует между снами
    day_minutes: dict  # сколько спит
    night_pause_minutes: dict
    night_minutes: dict

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if not isinstance(value, dict) or set(value) != {"from", "to"}:
                raise ValueError(f"в разделе sleep {field.name} должно содержать from и to")
            if value["from"] > value["to"]:
                raise ValueError(f"в разделе sleep {field.name}: from не должно быть больше to")


USUAL = SleepRule(
    {"from": 8, "to": 20}, {"from": 1, "to": 2}, {"from": 0.5, "to": 2}, {"from": 4, "to": 8}
)


class Naps:
    """night() — ночь ли сейчас. drowsy — во сколько раз этот вид любит спать сильнее обычного."""

    def __init__(self, rule=USUAL, night=lambda: False, drowsy=1.0):
        self._rule = rule
        self._night = night
        self.drowsy = drowsy

    def due(self, awake, luck):
        """Пора ли спать. awake — сколько секунд не спал, luck — случайное число от 0 до 1."""
        pause = self._rule.night_pause_minutes if self._night() else self._rule.day_pause_minutes
        return awake * self.drowsy >= self._between(pause, luck)

    def length(self, luck):
        """Сколько секунд проспит."""
        minutes = self._rule.night_minutes if self._night() else self._rule.day_minutes
        return self._between(minutes, luck) * self.drowsy

    @staticmethod
    def _between(minutes, luck):
        return (minutes["from"] + (minutes["to"] - minutes["from"]) * luck) * 60

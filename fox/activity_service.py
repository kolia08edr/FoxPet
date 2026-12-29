"""Связывает наблюдение за окнами, подсчёт времени и базу."""

from datetime import date, datetime

from PySide6.QtCore import QObject, QTimer, Signal

from fox.core.skills import Skill
from fox.core.hero import BreakDetector, Hero
from fox.core.tracker import ActivityTracker, Observation, Status, StudyMood, is_excluded
from fox.system.activity import current_sample, idle_seconds

SAMPLE_MS = 3000


class ActivityService(QObject):
    observed = Signal(object)  # Observation
    study_changed = Signal(bool)
    paused_changed = Signal(bool)
    leveled_up = Signal(int)
    boss_defeated = Signal(object)  # Victory
    progressed = Signal(object)  # день, за который добавилось время или перерыв

    def __init__(self, database, balance, sample=current_sample, idle=idle_seconds, today=date.today,
                 parent=None):
        super().__init__(parent)
        self._db = database
        self._balance = balance
        self._sample = sample
        self._idle = idle
        self._today = today
        self.exclusions = database.exclusions()
        self.tracker = ActivityTracker(
            self._save_segment, database.rules(), database.idle_limits()
        )
        self.tracker.set_paused(database.paused())
        self.last = Observation(Status.PAUSED if self.tracker.paused else Status.SKIPPED)
        self.last_program = None  # последнее наблюдение, где программа известна
        self.idle = 0.0  # секунд без ввода
        self._mood = StudyMood()
        self._breaks = BreakDetector(balance.breaks)
        # Время, записанное до появления опыта или перед сбоем, тоже засчитывается.
        database.reward_activity(balance, today())
        self.hero = Hero(database.experience(), balance)
        self._timer = QTimer(self, interval=SAMPLE_MS)
        self._timer.timeout.connect(self.tick)

    @property
    def paused(self):
        return self.tracker.paused

    def start(self):
        if not self.paused:
            self.tick()
            self._timer.start()

    def stop(self):
        self._timer.stop()
        self.tracker.flush()

    def tick(self):
        sample = self._sample(lambda program: is_excluded(self.exclusions, program))
        now = datetime.now()
        observation = self.tracker.observe(now, sample)
        self._check_break(now, observation)
        self._publish(observation)

    def _check_break(self, now, observation):
        idle = self.idle = self._idle()
        # Счёт идёт дольше обычного порога только у видео и чтения.
        watching = observation.status is Status.COUNTING and idle > self.limits.normal * 60
        self._update_breaks(now, idle, watching)

    def mark_present(self, now):
        """Человек точно за ПК, даже если давно не трогал мышь."""
        self._update_breaks(now, 0.0)

    def _update_breaks(self, now, idle, watching=False):
        if self._breaks.update(now, idle, watching):
            self._db.add_break(
                now.date(), Skill.HEALTH, self._balance.breaks.experience, self._balance
            )
            self.reload_hero()
            self.progressed.emit(now.date())

    @property
    def worked_minutes(self):
        return self._breaks.worked_minutes

    def _save_segment(self, segment):
        self._db.save_segment(segment)
        victories = self._db.reward_activity(self._balance, self._today())
        self.reload_hero()
        for victory in victories:
            self.boss_defeated.emit(victory)
        self.progressed.emit(segment.start.date())

    def reload_hero(self):
        old = self.hero.level.number
        self.hero = Hero(self._db.experience(), self._balance)
        if self.hero.level.number > old:
            self.leveled_up.emit(self.hero.level.number)

    def _publish(self, observation):
        self.last = observation
        if observation.program:
            self.last_program = observation
        if self._mood.update(datetime.now(), observation):
            self.study_changed.emit(self._mood.studying)
        self.observed.emit(observation)

    def set_paused(self, paused):
        if paused == self.paused:
            return
        self.tracker.set_paused(paused)
        self._breaks.reset()
        self._db.save_paused(paused)
        self.paused_changed.emit(paused)
        if paused:
            # На паузе окна вообще не опрашиваются.
            self._timer.stop()
            if self._mood.studying:
                self._mood = StudyMood()
                self.study_changed.emit(False)
            self._publish(Observation(Status.PAUSED))
        else:
            self.start()

    def today_totals(self):
        self.tracker.flush()
        return self._db.totals(date.today())

    def current_hero(self):
        self.tracker.flush()
        return self.hero

    def statistics(self, first, last):
        """({день: {категория: секунды}}, [(программа, секунды)])"""
        self.tracker.flush()
        return self._db.daily_totals(first, last), self._db.top_programs(first, last)

    def clear_history(self):
        self.tracker.flush()  # опыт за последние секунды не пропадёт
        self.tracker.forget()
        self._db.clear_history(date.today())
        self.last_program = None

    # --- настройки --------------------------------------------------------

    @property
    def rules(self):
        return list(self.tracker.rules)

    def set_rules(self, rules):
        self.tracker.rules = tuple(rules)
        self._db.save_rules(rules)

    @property
    def limits(self):
        return self.tracker.limits

    def set_limits(self, limits):
        self.tracker.limits = limits
        self._db.save_idle_limits(limits)

    def set_exclusions(self, programs):
        self.exclusions = list(programs)
        self._db.save_exclusions(programs)

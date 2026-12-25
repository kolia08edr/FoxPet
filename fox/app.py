"""Собирает приложение из частей."""

import argparse
import hashlib
import os
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from fox.activity_service import ActivityService
from fox.character_service import CharacterService, collect_facts
from fox.core.balance import load_balance
from fox.core.boredom import Boredom
from fox.core.character import CursorPlay, Topic
from fox.core.pet import Pet, State
from fox.core.phrases import PhraseError, load_phrases
from fox.core.text import format_coins
from fox.focus_service import FocusService
from fox.game_service import GameService
from fox.quest_service import QuestService
from fox.reminder_service import ReminderService
from fox.reward_service import RewardService
from fox.storage.database import Database
from fox.system import desktop, sound
from fox.system.github import GitHubReleases
from fox.ui.bubble import Bubble
from fox.ui.main_window import MainWindow
from fox.ui.pet_window import PetWindow
from fox.ui.sprites import load_item
from fox.ui.tray import Tray
from fox.ui.update_window import UpdateWindow
from fox.update_service import UpdateService


CHEERFUL = {Topic.GAMES, Topic.RETURNED, Topic.STUDY_AFTER_GAME, Topic.DAY_DONE, Topic.BOSS_LOW}


def default_data_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "FoxPet"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Лисёнок на рабочем столе")
    parser.add_argument(
        "--state", choices=[s.value for s in State],
        help="для проверки анимаций: закрепить одно состояние",
    )
    parser.add_argument(
        "--data-dir", type=Path, default=default_data_dir(),
        help="для разработки: другая папка с базой",
    )
    return parser.parse_args(argv)


def instance_name(data_dir):
    """Второй лисёнок нужен только для другой базы, например временной."""
    if data_dir == default_data_dir():
        return "FoxPetSingleInstance"
    path = os.path.normcase(data_dir.resolve())
    return f"FoxPetSingleInstance-{hashlib.sha256(path.encode()).hexdigest()[:16]}"


def start_position():
    """Над полом главного монитора, правее середины."""
    monitors = desktop.monitors()
    main = next((m for m in monitors if (m.bounds.left, m.bounds.top) == (0, 0)), monitors[0])
    return main.work.left + main.work.width * 2 // 3, main.work.bottom - 200


class FoxApp:
    def __init__(self, qt, data_dir, balance, phrases, state=None, arguments=()):
        self.database = Database(data_dir / "fox.db")
        self.service = ActivityService(self.database, balance)
        self.quests = QuestService(self.service, self.database, balance)
        self.game = GameService(self.service, self.quests, self.database, balance)
        self.focus = FocusService(self.service, self.game, balance.focus)
        # До окна питомца: подаренная шапка должна быть видна сразу.
        self.rewards = RewardService(
            self.service, self.quests, self.game, self.focus, self.database, balance,
            can_show=lambda: self.pet_window.can_tell(),
        )
        self.pet = Pet(*start_position())
        self.pet_window = PetWindow(
            self.pet, self.game.look, CursorPlay(balance.character), Boredom(balance.boredom),
            balance.boredom.bell_pause_seconds,
        )
        self.tray = Tray()
        self.bubble = Bubble(self.pet_window)
        self.reminders = ReminderService(
            self.service, self.quests, self.database,
            can_show=self.pet_window.can_tell,
            focus=self.focus,
        )
        self.character = CharacterService(
            self.service, self.focus, self.reminders, self.database, balance.character, phrases,
            can_act=lambda: not self.pet_window.fullscreen_now() and self.pet_window.isVisible(),
            stretch=self.pet.stretch,
            facts=lambda: collect_facts(self.service, self.quests, self.game, balance.character),
        )
        self.main_window = MainWindow(
            self.service, self.quests, self.game, self.rewards, self.reminders,
            self.focus, balance, self.tray.icon(),
        )

        self.updates = UpdateService(GitHubReleases(), arguments)
        self.update_window = UpdateWindow(self.updates, self.focus, self.tray.icon())
        self.updates.restart_requested.connect(qt.quit)
        self.tray.update_requested.connect(self.update_window.open)
        self.main_window.settings_tab.update_requested.connect(self.update_window.open)

        self._studying = False
        if state:
            self.pet.force(state)
        else:
            self.service.study_changed.connect(self._set_studying)
            self.quests.sad_changed.connect(self._update_mood)
            self.focus.active_changed.connect(self._update_mood)
        self.service.leveled_up.connect(
            lambda level: self._celebrate(f"Новый уровень: {level}!", "level")
        )
        self.quests.completed.connect(
            lambda quest: self._celebrate(f"Квест выполнен: {quest.title}", "quest")
        )
        self.service.boss_defeated.connect(self._celebrate_victory)
        self.game.look_changed.connect(self.pet_window.set_look)
        self.reminders.reminded.connect(self._remind)
        self.rewards.announced.connect(self._announce)
        self.character.remarked.connect(self._remark)
        self.pet_window.touched.connect(self.character.touched)
        self.pet_window.jingled.connect(self._jingle)
        self.pet_window.clicked.connect(self.main_window.open)
        self.tray.open_requested.connect(self.main_window.open)
        self.tray.hide_toggled.connect(self.pet_window.set_hidden_by_user)
        self.tray.focus_toggled.connect(self.focus.toggle)
        self.focus.changed.connect(lambda: self.tray.show_focus(self.focus))
        self.tray.show_focus(self.focus)
        self.tray.pause_toggled.connect(self.service.set_paused)
        self.tray.quit_requested.connect(qt.quit)
        for show in (self.tray.show_paused, self.pet_window.set_paused):
            self.service.paused_changed.connect(show)
            show(self.service.paused)
        qt.aboutToQuit.connect(self.close)

    def _set_studying(self, studying):
        self._studying = studying
        self._update_mood()

    def _update_mood(self, *_):
        """Учёба важнее грусти: если взялся за дело, лисёнок уже не один."""
        if self._studying or self.focus.active:
            self.pet.force(State.STUDY)
        else:
            self.pet.force(State.SAD if self.quests.sad else None)

    def _celebrate(self, text, sound):
        self.pet.cheer()
        self.character.quiet()
        if self.pet_window.hidden_by_user:
            return
        self.bubble.say(text)  # спрятан из-за полного экрана — скажет, когда появится
        if self.pet_window.isVisible():
            self._play(sound)

    def _celebrate_victory(self, victory):
        reward = f"{victory.item_title} и " if victory.item_title else ""
        coins = format_coins(round(victory.coins))
        self._celebrate(f"Босс «{victory.boss.title}» побеждён!\nНаграда: {reward}{coins}", "level")

    def _announce(self, text):
        self.pet.cheer()
        self._remind(text, "level")

    def _remind(self, text, sound="reminder"):
        """Напоминание приходит, даже если питомца скрыли через трей."""
        self.character.quiet()
        self.pet_window.calm()
        if self.pet_window.hidden_by_user:
            self.tray.showMessage("Лисёнок", text, self.tray.icon())
        else:
            self.bubble.say(text)
        self._play(sound)

    def _remark(self, topic, text):
        self.bubble.chat(text)
        if topic in CHEERFUL:
            self.pet.cheer()
        elif topic is Topic.NIGHT:
            self.pet.yawn()

    def _jingle(self):
        if not self.focus.active and self.pet_window.isVisible():
            self._play("bell", sound.play_if_silent)

    def _play(self, name, play=None):
        """Пока на каком-нибудь мониторе идёт игра или видео, молчит."""
        if self.reminders.preferences.sounds and not self.pet_window.fullscreen_now():
            (play or sound.play)(name)

    def start(self):
        self.tray.show()
        self.pet_window.start()
        self.service.start()
        if self.updates.result and not self.pet_window.fullscreen_now():
            self.update_window.open()  # чем закончилось обновление

    def close(self):
        """Вызывается и при выходе из Windows, поэтому время сохраняется здесь."""
        self.updates.cancel()
        self.focus.stop()
        self.service.stop()
        self.tray.hide()
        self.bubble.clear_all()
        self.database.close()


def run(argv=None):
    args = parse_args(argv)
    instance = desktop.SingleInstance(instance_name(args.data_dir))
    if instance.already_running:
        return 0
    qt = QApplication(sys.argv[:1])
    qt.setApplicationName("Лисёнок")
    qt.setStyle("Fusion")
    # Иначе в тёмной теме Qt закрашивает пустую галочку, и она похожа на включённую.
    qt.setPalette(qt.palette(), "QCheckBox")
    qt.setQuitOnLastWindowClosed(False)
    try:
        balance = load_balance()
        for item in balance.items:
            load_item(item.id)  # у каждой вещи должна быть картинка
        phrases = load_phrases()
    except PhraseError as error:
        QMessageBox.critical(None, "Лисёнок", f"Ошибка в файле config/phrases.toml:\n{error}")
        return 1
    except ValueError as error:
        QMessageBox.critical(None, "Лисёнок", f"Ошибка в файле config/balance.toml:\n{error}")
        return 1
    arguments = []
    if args.data_dir != default_data_dir():
        arguments = ["--data-dir", str(args.data_dir.resolve())]
    state = State(args.state) if args.state else None
    app = FoxApp(qt, args.data_dir, balance, phrases, state, arguments)
    app.start()
    return qt.exec()

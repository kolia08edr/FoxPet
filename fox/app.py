"""Собирает приложение из частей."""

import argparse
import hashlib
import os
import random
import sys
import textwrap
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from fox.activity_service import ActivityService
from fox.character_service import CharacterService, collect_facts
from fox.core.balance import load_balance
from fox.core.boredom import Boredom
from fox.core.categories import Category
from fox.core.character import Topic, in_hours
from fox.core.cursor import CursorPlay
from fox.core import i18n
from fox.core.i18n import tr, tx
from fox.core.pair import Pair
from fox.core.pet import Pet, State
from fox.core.phrases import check_species, load_phrases
from fox.core.scene import Actor
from fox.core.sleep import Naps
from fox.core.species import load_species
from fox.core.text import format_coins
from fox.core.tracker import Status
from fox.core.tasks import load_tasks
from fox.core.trips import load_trips
from fox.daily_service import DailyService
from fox.focus_service import FocusService
from fox.game_service import MAIN, SECOND, GameService
from fox.quest_service import QuestService
from fox.reminder_service import PRESENT_SECONDS, ReminderService
from fox.reward_service import RewardService
from fox.storage.database import Database, is_new, stored_language
from fox.system import desktop, sound
from fox.system.github import GitHubReleases
from fox.system.language import windows_language
from fox.trip_service import TripService
from fox.ui import theme
from fox.ui.bubble import CHAT_WIDTH, Bubble, Offer
from fox.ui.coin import CoinWindow
from fox.ui.main_window import MainWindow
from fox.ui.pet_window import PetWindow
from fox.ui.species_cards import ChoiceWindow
from fox.ui.sprites import load_coin, load_item, load_souvenir
from fox.ui.tray import Tray
from fox.ui.trip_box import confirm_recall
from fox.ui.update_window import UpdateWindow
from fox.ui.week_window import WeekWindow
from fox.update_service import UpdateService
from fox.week_service import WeekService


PAIR_STEP = 0.4  # чаще двоих питомцев не проверяем
QUIET = {Category.STUDY, Category.CREATIVE}  # в это время оба сидят тихо
WORK = QUIET | {Category.ORDER}  # а в это не встречаются друг с другом
CHEERFUL = {Topic.GAMES, Topic.RETURNED, Topic.STUDY_AFTER_GAME, Topic.DAY_DONE, Topic.BOSS_LOW}


def default_data_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "FoxPet"


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Питомец на рабочем столе")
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
    def __init__(self, qt, data_dir, balance, kinds, phrases, state=None, arguments=(), species=None,
                 language=None):
        """phrases — {id вида: Phrases}, species и language — питомец и язык для новой базы."""
        self.database = Database(data_dir / "fox.db", species, language)
        i18n.use(self.database.language())
        theme.use(self.database.style())
        self._chest_news = None  # новость, которую убирают, когда сундук открыт
        self.service = ActivityService(self.database, balance)
        self.quests = QuestService(self.service, self.database, balance)
        self.game = GameService(
            self.service, self.quests, self.database, balance, kinds=kinds,
        )
        self.focus = FocusService(self.service, self.game, balance.focus)
        self.trips = TripService(
            self.service, self.game, self.database, balance.trips, load_trips(),
            enabled=balance.trips_enabled,
        )
        self.daily = DailyService(
            self.service, self.quests, self.game, self.focus, self.database, balance, load_tasks()
        )
        # До окна питомца: подаренная шапка должна быть видна сразу.
        self.rewards = RewardService(
            self.service, self.quests, self.game, self.focus, self.database, balance,
            can_show=lambda: self.voice.can_tell(),
        )
        character = balance.character

        def night():
            return in_hours(datetime.now(), character.night_from, character.night_to)

        self.naps, self.friend_naps = (Naps(balance.sleep, night=night) for _ in range(2))
        self.boredom = Boredom(balance.boredom)
        self.cursor_play = CursorPlay(balance.cursor)
        self.overview = desktop.Overview()
        self.pet = Pet(*start_position(), naps=self.naps)
        self.pet_window = PetWindow(
            self.pet, self.game.look, self.cursor_play, self.boredom,
            balance.boredom.bell_pause_seconds, self.overview.fresh,
        )
        # Второй питомец. Игры с ним общие: вдвоём они играют не чаще, чем один.
        self.friend = Pet(*start_position(), naps=self.friend_naps)
        self.friend_window = PetWindow(
            self.friend, self.game.look, self.cursor_play, self.boredom,
            balance.boredom.bell_pause_seconds, self.overview.recent,
        )
        self.friend_window.guest = self.friend_window.hidden_by_user = True
        self.pair = Pair(balance.pair)
        self._friend_kind = None  # кто сейчас второй на экране
        self._pair_seen = 0.0
        self._senior = None  # кто старший в первом окне
        self._stays = None  # кто был старшим до него
        self._talker = self.pet_window  # кто скажет следующую реплику
        self._phrases = phrases
        self.coin = CoinWindow(self.pet_window, balance.finds.lie_seconds)
        self.coin.watch(self.friend_window)
        self.tray = Tray(self.game.species)
        self.bubble = Bubble(self.pet_window)
        self.reminders = ReminderService(
            self.service, self.quests, self.database,
            can_show=lambda: self.voice.can_tell(),
            focus=self.focus,
        )
        self.character = CharacterService(
            self.service, self.focus, self.reminders, self.database, balance.character,
            phrases[self.game.species.id],
            can_act=lambda: not self.voice.fullscreen_now() and self.voice.isVisible(),
            stretch=lambda: self.voice.pet.stretch(),
            facts=lambda: collect_facts(self.service, self.quests, self.game, balance.character),
        )
        self.main_window = MainWindow(
            self.service, self.quests, self.game, self.rewards, self.reminders,
            self.focus, self.trips, balance, self.tray.icon(),
            self.daily, self.open_chests, self._cast,
        )

        self.updates = UpdateService(GitHubReleases(), arguments)
        self.update_window = UpdateWindow(self.updates, self.focus, self.tray.icon())
        self.weeks = WeekService(
            self.service, self.focus, self.database, balance, can_offer=self._can_offer,
        )
        self.weeks.offered.connect(self._offer_week)
        self.week_window = None  # собирается, когда его попросят
        self.main_window.week_requested.connect(self._open_week)
        self.tray.week_requested.connect(self._open_week)
        self.updates.restart_requested.connect(qt.quit)
        self.tray.update_requested.connect(self._open_updates)
        self.main_window.update_requested.connect(self._open_updates)
        self.main_window.language_chosen.connect(self._change_language)
        self.main_window.style_chosen.connect(self._change_style)

        self._become(self.game.species)
        self.game.species_changed.connect(self._become)
        self._studying = False
        self._fixed_state = bool(state)
        if state:
            self.pet.force(state)
        else:
            self.service.study_changed.connect(self._set_studying)
            self.quests.sad_changed.connect(self._update_mood)
            self.focus.active_changed.connect(self._update_mood)
        self.service.leveled_up.connect(
            lambda level: self._celebrate(tr("message.level", n=level), "level")
        )
        self.quests.completed.connect(
            lambda quest: self._celebrate(tr("quests.completed", title=quest.name), "quest")
        )
        self.service.boss_defeated.connect(self._celebrate_victory)
        self.daily.changed.connect(self._share_chest)
        self._share_chest(delay=5)
        self.daily.chest_found.connect(self._show_chest)
        self.daily.task_done.connect(self._celebrate_task)
        self.coin.picked.connect(self._pick_coin)
        self.coin.missed.connect(self._miss_coin)
        self.game.look_changed.connect(self._show_look)
        self.game.pair_changed.connect(self._regroup)
        self.reminders.reminded.connect(self._remind)
        self.rewards.announced.connect(self._announce)
        self.character.remarked.connect(self._remark)
        for window in (self.pet_window, self.friend_window):
            self._listen(window)
        self.tray.open_requested.connect(self.main_window.open)
        self.tray.hide_toggled.connect(self._hide_all)
        self.tray.pet_toggled.connect(
            lambda role, on: self.game.set_hidden(None if on else role)
        )
        self.tray.show_pair(self.game)
        self.tray.focus_toggled.connect(self.focus.toggle)
        self.focus.changed.connect(lambda: self.tray.show_focus(self.focus))
        self.tray.show_focus(self.focus)
        self._waiting = []  # важное, что ждёт конца полного экрана, пока питомец в походе
        # Вернулся, пока программа была закрыта: сейчас войдёт и всё расскажет.
        self.pet_window.away = self.trips.away or self.trips.story_waits
        self.trips.departed.connect(self.pet_window.depart)
        self.trips.returned.connect(self._trip_back)
        self.trips.changed.connect(lambda: self.tray.show_trip(self.trips))
        self.tray.show_trip(self.trips)
        self.tray.trip_requested.connect(self.trips.start)
        self.tray.recall_requested.connect(self._recall)
        self.pet_window.left.connect(self._pass_messages)
        self.pet_window.shown.connect(self._change_voice)
        self.service.observed.connect(self._catch_up)
        self.tray.pause_toggled.connect(self.service.set_paused)
        self.tray.quit_requested.connect(qt.quit)
        for show in (
            self.tray.show_paused, self.pet_window.set_paused, self.friend_window.set_paused,
        ):
            self.service.paused_changed.connect(show)
            show(self.service.paused)
        qt.aboutToQuit.connect(self.close)

    def _become(self, species):
        """Всё, чем виды отличаются, кроме рисунков: они меняются вместе с Look."""
        self._stays, self._senior = self._senior, species
        self.pet_window.calm()
        self.pet.config = species.motion
        self.naps.drowsy = species.drowsy
        if species is self._friend_kind and self.friend_window.isVisible():
            # Первого скрыли, и старшим стал второй: на экране он остаётся где был.
            self.pet_window.appear(self.friend.x, self.friend.y)
        self._share_games()
        self._next_talker()
        self.tray.show_species(species)
        self.main_window.setWindowTitle(species.title)
        for window in (self.main_window, self.update_window):
            window.setWindowIcon(self.tray.icon())

    # --- двое питомцев ----------------------------------------------------

    @property
    def voice(self):
        """Кто приносит сундук и важные новости: старший, а пока он в походе — второй."""
        alone = self._friend_kind is None or not self.pet_window.away
        return self.pet_window if alone else self.friend_window

    def _listen(self, window):
        window.touched.connect(lambda topic: self._touched(window, topic))
        window.jingled.connect(self._jingle)
        window.clicked.connect(self.main_window.open)
        window.chest_clicked.connect(self.open_chests)
        window.dug.connect(lambda: self._drop_coin(window))
        window.scanned.connect(self._keep_company)
        window.find_due = lambda: (
            window is self.voice and self.daily.find_due() and not self.coin.waiting
        )

    def _kind(self, window):
        return self.game.species if window is self.pet_window else self._friend_kind

    def _show_look(self, look):
        self.pet_window.set_look(look)
        if self.game.friend_look:
            self.friend_window.set_look(self.game.friend_look)

    def _hide_all(self, hidden):
        self.pet_window.set_hidden_by_user(hidden)
        if self._friend_kind:
            self.friend_window.set_hidden_by_user(hidden)

    def _regroup(self):
        """Второго завели, сменили, скрыли или показали."""
        new, old = self.game.friend, self._friend_kind
        self._friend_kind = new
        self.tray.show_pair(self.game)
        if new is None:
            self.friend_window.leave_screen()
        elif new is not old:
            self.friend_window.calm()
            self.friend.config = new.motion
            self.friend_naps.drowsy = new.drowsy
            self.friend_window.set_look(self.game.friend_look)
            if old is None:
                here, aside = (self.pet.x, self.pet.y - 1), self._beside()
                if new is self._stays and self.pet_window.at_home:
                    # Вернули главного: кто был на экране, остаётся на месте.
                    here, aside = aside, here
                    self.pet_window.appear(*here)
                self.friend.appear(*aside)
                self.friend_window.hidden_by_user = self.tray.hide_action.isChecked()
                self.friend_window.start()
        self._share_games()
        self._change_voice()

    def _cast(self):
        """Кто сейчас в сценке на вкладке «Герой». Скрытого там нет, а ушедший в поход есть."""
        game = self.game
        hidden = {MAIN: game.main, SECOND: game.second}.get(game.hidden)
        cast = []
        for window, kind, look in (
            (self.pet_window, game.species, game.look),
            (self.friend_window, self._friend_kind, game.friend_look),
        ):
            gone = window.hidden_by_user and not window.away
            if kind is None or look is None or kind is hidden or gone:
                continue
            pet = window.pet
            actor = Actor(kind.title, look, pet.state, pet.facing, pet.pose, window.away)
            cast.insert(0 if kind is game.main else len(cast), actor)
        return cast

    def _beside(self):
        """Место для второго: на том же полу, где больше свободного места."""
        if not self.pet_window.isVisible():
            return start_position()
        platform, aside = self.pet.platform, 3 * self.pet_window.pixels()
        if platform is not None and platform.right - self.pet.x < aside:
            aside = -aside
        return self.pet.x + aside, self.pet.y - 1

    def _keep_company(self):
        """Чья очередь бодрствовать и не пора ли питомцам встретиться."""
        now = time.monotonic()
        if self._friend_kind is None or now - self._pair_seen < PAIR_STEP:
            return
        self._pair_seen = now
        windows = self.pet_window, self.friend_window
        seen = self.service.last
        category = seen.category if seen.status is Status.COUNTING else None
        awake = self.pair.awake
        self.pair.step(
            now, [w.pet if w.isVisible() and w.at_home else None for w in windows],
            [self._kind(w).id for w in windows], self.pet_window.pixels(),
            working=category in WORK, calm=category in QUIET or self.focus.active,
        )
        if self.pair.awake != awake:
            self._share_games()

    def _share_games(self):
        """Играет тот, кто бодрствует, и так часто, как любит его вид."""
        kind = self._friend_kind if self.pair.awake else None
        self.boredom.playful = self.cursor_play.playful = (kind or self.game.species).playful

    def _change_voice(self):
        """Старший ушёл или вернулся: новости, сундук и книга переходят к другому."""
        self.bubble.attach(self.voice)
        self._share_chest()
        self._next_talker()
        if not self._fixed_state:
            self._update_mood()

    def _next_talker(self):
        """Болтают по очереди, у каждого вида свои фразы."""
        here = [w for w in (self.pet_window, self.friend_window) if self._kind(w) and w.isVisible()]
        self._talk_as(random.choice(here) if here else self.voice)

    def _talk_as(self, window):
        self._talker = window
        self.character.set_phrases(self._phrases[self._kind(window).id])

    def _touched(self, window, topic):
        self._talk_as(window)
        self.character.touched(topic)

    def _say(self, text):
        self.bubble.attach(self.voice)
        self.bubble.say(text)

    def _trip_back(self):
        """Обычно входит тот, кто уходил. Если его за это время скрыли, старшим становится второй."""
        self.game.settle(back=True)
        self.pet_window.come_back()

    # --- итоги недели -----------------------------------------------------

    def _can_offer(self):
        voice = self.voice
        free = voice.isVisible() and voice.at_home and not self.bubble.isVisible()
        return free and not voice.fullscreen_now()

    def _offer_week(self, monday):
        """Окно само не открывается: только по щелчку на облачке."""
        self.character.quiet()
        text = textwrap.fill(tr("week.offer"), CHAT_WIDTH)
        self._say(Offer(text, lambda: self._open_week(monday)))

    def _open_week(self, monday=None):
        if self.week_window is None:
            self.week_window = WeekWindow(self.weeks, self._looks, self.tray.icon())
        self.week_window.open(monday)

    def _looks(self):
        return [look for look in (self.game.look, self.game.friend_look) if look]

    def _open_updates(self):
        self.update_window.open()

    # --- стиль и язык -----------------------------------------------------

    def _change_style(self, name):
        """Красит окна сразу, как только список стилей закроется."""
        self.database.save_style(name)
        QTimer.singleShot(0, lambda: theme.use(name))

    def _change_language(self, language):
        """Меняет язык сразу. Окна собираются заново, когда список языков уже закрылся."""
        self.database.save_language(i18n.use(language))
        QTimer.singleShot(0, self._translate)

    def _translate(self):
        self.main_window.translate()
        self.main_window.setWindowTitle(self.game.species.title)
        old, visible = self.update_window, self.update_window.isVisible()
        self.update_window = UpdateWindow(self.updates, self.focus, self.tray.icon())
        if visible:
            self.update_window.setGeometry(old.geometry())
            self.update_window.show()
        old.hide()
        old.deleteLater()
        if week := self.week_window:
            self.week_window = None
            if week.isVisible():
                self._open_week(week.monday)
                self.week_window.move(week.pos())
            week.hide()
            week.deleteLater()
        self.tray.show_texts()
        self.tray.show_species(self.game.species)
        self.tray.show_pair(self.game)
        self.tray.show_focus(self.focus)
        self.tray.show_trip(self.trips)

    def _set_studying(self, studying):
        self._studying = studying
        self._update_mood()

    def _update_mood(self, *_):
        """Учёба важнее грусти: если взялся за дело, лисёнок уже не один."""
        busy = self._studying or self.focus.active
        mood = State.SAD if self.quests.sad else None
        for window in (self.pet_window, self.friend_window):
            studies = busy and window is self.voice  # второй в это время тихо отдыхает
            window.set_may_leave_book(studies and not self.focus.active)
            window.pet.force(State.STUDY if studies else mood)

    def _celebrate(self, text, sound):
        voice = self.voice
        voice.pet.cheer()
        self.character.quiet()
        if voice.hidden_by_user:
            return
        if voice.away:
            self._send(text)
        else:
            self._say(text)  # спрятан из-за полного экрана — скажет, когда появится
        if voice.isVisible() or voice.away:
            self._play(sound)

    def _celebrate_victory(self, victory):
        loot = format_coins(round(victory.coins))
        if victory.item_title:
            loot = tr("boss.loot_item", item=tx(victory.item_title), coins=loot)
        won = tr("boss.victory", title=victory.boss.title)
        self._celebrate(f"{won}\n{tr('boss.loot', loot=loot)}", "level")

    def _announce(self, text):
        self.voice.pet.cheer()
        self._remind(text, "level")

    def _remind(self, text, sound="reminder"):
        """Напоминание приходит, даже если питомца скрыли через трей."""
        self.character.quiet()
        voice = self.voice
        voice.calm()
        if voice.hidden_by_user:
            self.tray.showMessage(self.game.species.title, text, self.tray.icon())
        elif voice.away:
            self._send(text)
        else:
            self._say(text)
        self._play(sound)

    # --- сундук, задание дня и монетки ------------------------------------

    def _show_chest(self):
        self._chest_news = tr("chest.news_away" if self.voice.away else "chest.news")
        self._celebrate(self._chest_news, "quest")
        self._share_chest(delay=3)

    def open_chests(self):
        if coins := self.daily.open_chests():
            voice = self.voice
            voice.open_chest()
            if voice.at_home and not voice.hidden_by_user:
                news = tr("chest.content", coins=format_coins(round(coins)))
                self.bubble.renew(self._chest_news or news, news)
            self._play("level")

    def _celebrate_task(self, task, coins):
        done = tr("quests.task_done", title=task.name)
        self._celebrate(f"{done}\n+{format_coins(coins)}", "quest")

    def _share_chest(self, delay=0.0):
        """Сундук один, и приносит его тот, кто сейчас за старшего."""
        for window in (self.pet_window, self.friend_window):
            window.set_chest(window is self.voice and bool(self.daily.chests), delay)

    def _drop_coin(self, window):
        self.daily.finds.plan()
        self.coin.drop(self.daily.finds.value(), window)

    def _pick_coin(self, value):
        if coins := self.daily.pick_find(value):
            if not self.bubble.isVisible():
                self.bubble.attach(self.voice)
            self.bubble.chat(f"+{format_coins(round(coins))}")
            self._play("coin")

    def _miss_coin(self, again):
        """Монетку никто не взял. Если её не успели увидеть, скоро выкопает снова."""
        if again:
            self.daily.finds.hurry()

    # --- поход ------------------------------------------------------------

    def _send(self, text):
        """Пока питомца нет, важное приходит из трея, но не поверх полного экрана."""
        if self.pet_window.fullscreen_now():
            self._waiting.append(text)
        else:
            self.tray.showMessage(self.game.species.title, text, self.tray.icon())

    def _pass_messages(self):
        """Ушёл и не успел сказать: говорит тот, кто остался, а если дома пусто, то трей."""
        self._change_voice()
        if self.voice.away and (waiting := self.bubble.take()):
            self._send("\n".join(waiting))

    def _recall(self):
        if self.trips.away and confirm_recall(self.trips, self.game.species):
            self.trips.recall()

    def _catch_up(self, observation):
        """Досказывает то, что ждало: важное после полного экрана и историю о походе."""
        if self._waiting and not self.pet_window.fullscreen_now():
            waiting, self._waiting = self._waiting, []
            if self.voice.away:
                self._send("\n".join(waiting))
            elif not self.voice.hidden_by_user:
                for text in waiting:
                    self._say(text)
        if not self.trips.story_waits or observation.status is Status.PAUSED:
            return
        here = self.service.idle <= PRESENT_SECONDS
        if here and not self.focus.active and self.pet_window.at_home and self.pet_window.can_tell():
            self._tell_story()

    def _tell_story(self):
        story = self.trips.trip.tale
        loot = tr("trip.story_loot", loot=self.trips.loot())
        self.trips.told()
        text = f"{story}\n{loot}" if self.pet_window.hidden_by_user else (
            f"{textwrap.fill(story, CHAT_WIDTH)}\n{textwrap.fill(loot, CHAT_WIDTH)}"
        )
        self._announce(text)

    def _remark(self, topic, text):
        window = self._talker
        if not self.bubble.isVisible():
            self.bubble.attach(window)
        self.bubble.chat(text)
        if topic in CHEERFUL:
            window.pet.cheer()
        elif topic is Topic.NIGHT:
            window.pet.yawn()
        self._next_talker()

    def _jingle(self):
        if not self.focus.active and self.voice.isVisible():
            self._play("bell", sound.play_if_silent)

    def _play(self, name, play=None):
        """Пока на каком-нибудь мониторе идёт игра или видео, молчит."""
        if self.reminders.preferences.sounds and not self.pet_window.fullscreen_now():
            (play or sound.play)(name)

    def start(self):
        self.tray.show()
        self.pet_window.start()
        self._regroup()
        if self.trips.story_waits:
            self.pet_window.come_back()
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
        self.coin.hide()
        self.database.close()


def run(argv=None):
    args = parse_args(argv)
    instance = desktop.SingleInstance(instance_name(args.data_dir))
    if instance.already_running:
        return 0
    qt = QApplication(sys.argv[:1])
    qt.setApplicationName("FoxPet")
    qt.setStyle("Fusion")
    theme.use(theme.DEFAULT)  # свой стиль известен, когда откроется база
    qt.setQuitOnLastWindowClosed(False)
    language = stored_language(args.data_dir / "fox.db")
    try:
        i18n.use(language or i18n.language_for(windows_language()))
    except i18n.LanguageError as error:
        QMessageBox.critical(None, "FoxPet", f"Ошибка в файле config/lang/{error}")
        return 1
    reading = "balance.toml"
    try:
        balance = load_balance()
        for item in balance.items:
            load_item(item.id)  # у каждой вещи должна быть картинка
        reading = "trips.toml"
        for souvenir in load_trips().souvenirs:
            load_souvenir(souvenir.id)
        reading = "tasks.toml"
        load_tasks()
        load_coin(8)
        reading = "species.toml"
        kinds = load_species()
        reading = "phrases.toml"
        check_species(kinds)
        phrases = {kind.id: load_phrases(species=kind, kinds=kinds) for kind in kinds}
    except ValueError as error:
        QMessageBox.critical(None, "FoxPet", tr("message.config_error", file=reading, error=error))
        return 1
    arguments = []
    if args.data_dir != default_data_dir():
        arguments = ["--data-dir", str(args.data_dir.resolve())]
    state = State(args.state) if args.state else None
    species = None
    if len(kinds) > 1 and state is None and is_new(args.data_dir / "fox.db"):
        choice = ChoiceWindow(kinds, balance.change_price)
        if choice.exec() != QDialog.DialogCode.Accepted:
            return 0  # ничего не создано, в следующий раз спросим снова
        species = choice.species.id
    app = FoxApp(qt, args.data_dir, balance, kinds, phrases, state, arguments, species, i18n.current())
    app.start()
    return qt.exec()

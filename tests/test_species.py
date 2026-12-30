"""Виды питомцев: описание, рисунки, фразы, первый запуск и смена в магазине."""

import json
import os
import re
import sqlite3
import textwrap
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

import fox.app
from fox.activity_service import ActivityService
from fox.core.balance import load_balance
from fox.core.character import Topic
from fox.core.items import ItemKind, Look
from fox.core.pet import HUNT, State
from fox.core.phrases import PHRASES_PATH, check_species, load_phrases
from fox.core.skills import Skill
from fox.core.species import (
    SPECIES_PATH, SpeciesError, change_refusal, find_species, load_species,
)
from fox.focus_service import FocusService
from fox.game_service import GameService
from fox.paths import ASSETS_DIR
from fox.quest_service import QuestService
from fox.storage.database import MIGRATIONS, Database, is_new
from fox.ui.bubble import CHAT_WIDTH
from fox.ui.inventory_tab import InventoryTab
from fox.ui.species_cards import ChoiceWindow
from fox.ui.sprites import load_animations
from fox.ui.tray import Tray

KINDS = load_species()
FOX, CAT, PANDA = KINDS
FORMS = ["", *(f"{skill.value}_{n}" for skill in Skill for n in (2, 3) if skill.value in (
    "intellect", "creativity", "order", "health"))]
TEXT = SPECIES_PATH.read_text(encoding="utf-8")
each_kind = pytest.mark.parametrize("kind", KINDS, ids=lambda kind: kind.id)
new_kind = pytest.mark.parametrize("kind", KINDS[1:], ids=lambda kind: kind.id)


@pytest.fixture(scope="module", autouse=True)
def qt():
    yield QApplication.instance() or QApplication([])


# --- описание ---------------------------------------------------------------


def test_kinds():
    assert [kind.id for kind in KINDS] == ["fox", "cat", "panda"]
    assert [kind.title for kind in KINDS] == ["Лисёнок", "Котёнок", "Панда"]
    assert [kind.female for kind in KINDS] == [False, False, True]
    assert [kind.agree("Я {рад|рада}.") for kind in (CAT, PANDA)] == ["Я рад.", "Я рада."]
    assert find_species(KINDS, "cat") is CAT and find_species(KINDS, "dragon") is FOX


def test_cat_is_quick_and_panda_is_slow():
    speeds = [kind.motion.walk_speed for kind in (PANDA, FOX, CAT)]
    assert speeds == sorted(speeds) and len(set(speeds)) == 3
    assert CAT.playful > FOX.playful > PANDA.playful and CAT.drowsy < FOX.drowsy < PANDA.drowsy


def test_new_kind_is_only_a_folder_and_a_record(tmp_path):
    """Код не знает о видах ничего, кроме записи в файле."""
    record = '''
[[species]]
id = "owl"
names = { who = "сова", of = "совы", to = "сове", whom = "сову", by = "совой", about = "сове" }
gender = "f"
description = "Не спит по ночам."
sprites = "species/panda"
'''
    path = tmp_path / "species.toml"
    path.write_text(TEXT + record, encoding="utf-8")
    kinds = load_species(path)
    check_species(kinds)
    owl = find_species(kinds, "owl")
    assert owl.title == "Сова" and owl.motion == FOX.motion
    assert load_phrases(species=owl, kinds=kinds).choices(Topic.PETTED)
    assert set(load_animations(32, Look(body=owl.body))) == set(load_animations(32))
    window = ChoiceWindow(kinds, 1000)
    assert set(window.buttons) == {"fox", "cat", "panda", "owl"}


@pytest.mark.parametrize("old, new, message", [
    ('id = "cat"', 'id = "fox"', "одинаковый"),
    ('id = "fox"', 'id = "dog"', "первым"),
    ('id = "cat"', 'id = "cat"\ncolor = "red"', "color"),
    ('gender = "f"', 'gender = "она"', "gender"),
    ('who = "котёнок", ', "", "who"),
    ("walk_speed = 85", "walk_sped = 85", "walk_sped"),
    ("walk_speed = 85", 'walk_speed = "быстро"', "число"),
    ("playful = 1.2", "playful = 0", "больше нуля"),
    ("[species.phrases.petted]", "[species.phrases.pettted]", "pettted"),
])
def test_mistakes_are_explained(tmp_path, old, new, message):
    assert old in TEXT
    path = tmp_path / "species.toml"
    path.write_text(TEXT.replace(old, new), encoding="utf-8")
    with pytest.raises(SpeciesError, match=message):
        check_species(load_species(path))


# --- рисунки ----------------------------------------------------------------


@each_kind
def test_every_form_has_every_state(kind):
    first = load_animations(32, Look(body=kind.body))
    assert set(first) >= {state for state in State}
    for form in FORMS:
        animations = load_animations(32, Look(form, body=kind.body))
        assert {s: len(a.right) for s, a in animations.items()} == {
            s: len(a.right) for s, a in first.items()}
        for state, animation in animations.items():
            for frame in (*animation.right, *animation.left):
                assert not frame.isNull() and frame.width() == 32
            if form:
                pairs = zip(animation.right, first[state].right)
                assert any(a.toImage() != b.toImage() for a, b in pairs), (form, state)


@each_kind
def test_everything_in_a_look_is_drawn(kind):
    """Каждая вещь видна в каждом кадре, кроме домика: он только во сне."""
    plain = load_animations(32, Look("order_3", body=kind.body))
    for item in load_balance().items:
        dressed = load_animations(32, Look("order_3", body=kind.body, **{item.kind.value: item.id}))
        for state in plain:
            house = item.kind is ItemKind.HOUSE
            pairs = list(zip(dressed[state].right, plain[state].right))
            changed = [a.toImage() != b.toImage() for a, b in pairs]
            if house:
                assert any(changed) == (state in (State.SLEEP, State.GRUMBLE)), (item.id, state)
            elif state not in (State.CHEST, State.TREASURE):  # сундук закрывает шею
                assert all(changed), (item.id, state)


@new_kind
def test_drawings_are_their_own(kind):
    foxy, own = load_animations(32), load_animations(32, Look(body=kind.body))
    for state in own:
        assert own[state].right[0].toImage() != foxy[state].right[0].toImage()


@each_kind
def test_one_time_states_last_as_long_as_the_drawings(kind):
    path = ASSETS_DIR / kind.body.sprites / "animations.json"
    states = json.loads(path.read_text(encoding="utf-8"))["states"]
    own = ("yawn", "happy", "stretch", "shake", "petted", "grumble")
    for name in (*(own if kind is not FOX else ()), *HUNT - {State.STALK}):
        name = State(name).value
        rounds = getattr(kind.motion, f"{name}_time") * 1000 / states[name]["frame_ms"]
        rounds /= len(states[name]["heads"]) / states[name].get("poses", 1)
        assert rounds >= 0.99 and abs(rounds - round(rounds)) < 0.4, (name, rounds)


# --- фразы ------------------------------------------------------------------


def own_texts(kind):
    common = load_phrases(species=FOX_WITHOUT_PHRASES, kinds=KINDS)
    mine = load_phrases(species=kind, kinds=KINDS)
    return {
        text for part, base in ((mine.usual, common.usual), (mine.gentle, common.gentle))
        for topic in Topic for text in part[topic] if text not in base[topic]
    }


FOX_WITHOUT_PHRASES = FOX.__class__(**{**FOX.__dict__, "phrases": {}})


@new_kind
def test_has_own_phrases(kind):
    own = {text for section in kind.phrases.values() for texts in section.values() for text in texts}
    assert len(own) >= 25
    for text in map(kind.agree, own):
        assert len(textwrap.wrap(text, CHAT_WIDTH)) <= 3
        assert text == text.strip() and "  " not in text and text[-1] in ".!?…"
        assert not re.search(r"[A-Za-z]", re.sub(r"{\w+}|Ctrl\+Z", "", text)), text


@each_kind
def test_nobody_speaks_for_another_kind(kind):
    words = {"fox": "лис(?!т)", "cat": "кот[её]н|мяу|когт", "panda": "панд|бамбук"}
    foreign = "|".join(pattern for other, pattern in words.items() if other != kind.id)
    phrases = load_phrases(species=kind, kinds=KINDS)
    for part in (phrases.usual, phrases.gentle):
        for texts in part.values():
            for text in texts:
                assert not re.search(rf"\b(?:{foreign})", text.lower()), text
                assert "|" not in text


def old_file(tmp_path):
    """Файл прежней версии: без format, лисьи фразы вместе с общими."""
    text = re.sub(r"format = 2.*\n", "", PHRASES_PATH.read_text(encoding="utf-8"))
    text = text.replace("[petted]\nphrases = [", '[petted]\nphrases = [\n    "Моя фраза.",', 1)
    fox_phrase = FOX.phrases["petted"]["phrases"][0]
    text = text.replace("[petted]\nphrases = [", f'[petted]\nphrases = [\n    "{fox_phrase}",', 1)
    path = tmp_path / "phrases.toml"
    path.write_text(text, encoding="utf-8")
    return path, fox_phrase


def test_old_phrases_still_work(tmp_path):
    path, fox_phrase = old_file(tmp_path)
    texts = {
        kind.id: load_phrases(path, kind, KINDS).choices(Topic.PETTED) for kind in KINDS
    }
    assert all("Моя фраза." in found for found in texts.values())
    assert fox_phrase in texts["fox"] and len(texts["fox"]) == len(set(texts["fox"]))
    for kind in (CAT, PANDA):
        assert fox_phrase not in texts[kind.id]
        assert kind.agree(kind.phrases["petted"]["phrases"][0]) in texts[kind.id]


def test_silenced_topic_is_silent_for_every_kind(tmp_path):
    text = re.sub(r"\[petted\]\nphrases = \[.*?\n\]", "[petted]\nphrases = []",
                  PHRASES_PATH.read_text(encoding="utf-8"), flags=re.DOTALL)
    path = tmp_path / "phrases.toml"
    path.write_text(text, encoding="utf-8")
    assert all(load_phrases(path, kind, KINDS).choices(Topic.PETTED) == () for kind in KINDS)


# --- база -------------------------------------------------------------------


@pytest.fixture
def path(tmp_path):
    return tmp_path / "данные" / "fox.db"


def test_new_database_remembers_the_choice(path):
    assert is_new(path)
    Database(path, "panda").close()
    assert not is_new(path)
    database = Database(path, "cat")  # на готовую базу выбор не влияет
    assert database.species() == "panda"
    database.close()


@pytest.mark.parametrize("version", range(1, len(MIGRATIONS) + 1))
def test_old_database_is_a_fox(path, version):
    path.parent.mkdir()
    old = sqlite3.connect(path)
    for script in MIGRATIONS[:version]:
        old.executescript(script)
    old.execute(f"PRAGMA user_version = {version}")
    old.commit()
    old.close()
    assert not is_new(path)
    database = Database(path)
    assert database.species() == "fox"
    database.close()


def test_change_is_all_or_nothing(path, monkeypatch):
    database = Database(path)
    database.add_coins(1500)
    assert not database.change_species("fox", 1000) and database.coins() == 1500
    with monkeypatch.context() as broken:
        broken.setattr(database, "_save_setting", lambda *_: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            database.change_species("cat", 1000)
    assert (database.coins(), database.species()) == (1500, "fox")
    assert database.change_species("cat", 1000)
    assert not database.change_species("cat", 1000)  # второй щелчок
    assert not database.change_species("panda", 1000)  # уже не хватает
    database.close()
    database = Database(path)
    assert (database.coins(), database.species()) == (500, "cat")
    database.close()


# --- первый запуск ----------------------------------------------------------


@pytest.fixture
def launch(monkeypatch, tmp_path):
    """run() без настоящего питомца: возвращает (код, id вида или "нет")."""
    folder = tmp_path / "новая"
    started = []

    class App:
        def __init__(self, qt, data_dir, balance, kinds, phrases, state, arguments, species, language):
            started.append((species, set(phrases)))

        def start(self):
            pass

    class Qt:
        def __new__(cls, argv):
            return QApplication.instance()

    monkeypatch.setattr(fox.app, "QApplication", Qt)
    monkeypatch.setattr(QApplication, "exec", lambda *_: 0)
    monkeypatch.setattr(fox.app, "FoxApp", App)

    def start(answer=None):
        asked = []

        class Choice(ChoiceWindow):
            def exec(self):
                asked.append(set(self.buttons))
                if answer:
                    self.buttons[answer].click()
                else:
                    self.reject()
                return self.result()

        monkeypatch.setattr(fox.app, "ChoiceWindow", Choice)
        started.clear()
        assert fox.app.run(["--data-dir", str(folder)]) == 0
        return asked, [species for species, _ in started]

    start.folder = folder
    return start


@each_kind
def test_first_launch_asks(launch, kind):
    assert launch(kind.id) == ([{"fox", "cat", "panda"}], [kind.id])


def test_closing_the_choice_creates_nothing(launch):
    assert launch() == ([{"fox", "cat", "panda"}], [])
    assert not launch.folder.exists()
    assert launch("cat")[1] == ["cat"]  # в следующий раз спросит снова


def test_existing_database_is_not_asked(launch):
    Database(launch.folder / "fox.db").close()
    assert launch() == ([], [None])


def test_the_only_kind_is_not_asked(launch, monkeypatch):
    monkeypatch.setattr(fox.app, "load_species", lambda: KINDS[:1])
    assert launch() == ([], [None])


def test_choice_window():
    window = ChoiceWindow(KINDS, 1000)
    assert window.species is None and window.windowTitle() == "FoxPet"
    assert not any(button.autoDefault() for button in window.buttons.values())
    window.buttons["panda"].click()
    assert window.species is PANDA and window.result() == QDialog.DialogCode.Accepted


# --- магазин ----------------------------------------------------------------


@pytest.mark.parametrize("price, coins, focusing, message", [
    (1000, 1000, False, None),
    (1000, 5000, True, "фокус"),
    (1000, 973, False, "не хватает ещё 27"),
    (1000, 0, False, "1000 монет"),
])
def test_refusal(price, coins, focusing, message):
    text = change_refusal(price, coins, focusing)
    assert text is None if message is None else message in text


@pytest.fixture
def shop(monkeypatch):
    database = Database(":memory:")
    balance = load_balance()
    activity = ActivityService(database, balance, lambda _: None, idle=lambda: 0)
    quests = QuestService(activity, database, balance, lambda: date(2026, 12, 26))
    game = GameService(activity, quests, database, balance)
    focus = FocusService(activity, game, balance.focus)
    tab = InventoryTab(game, focus)
    tab.show()
    tab.db, tab.game, tab.focus, tab.said = database, game, focus, []
    tab.alone = GameService(activity, quests, database, balance, kinds=KINDS[:1])
    tab.answer = "Сменить"

    def answer(dialog):
        tab.said.append(f"{dialog.text()} {dialog.informativeText()}")
        next(b for b in dialog.buttons() if b.text() == tab.answer).click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    yield tab
    tab.hide()
    focus.stop()
    activity.stop()
    database.close()


def test_change_and_back(shop):
    scarf = next(item for item in shop.game.items if item.id == "scarf")
    shop.db.add_coins(2100 + scarf.price)
    shop.game.buy(scarf)
    shop.game.refresh()
    before = shop.game.owned(), shop.db.experience(), shop.db.rules()
    assert set(shop.species_buttons) == {"cat", "panda"}
    changes = []
    shop.game.species_changed.connect(changes.append)
    shop.species_buttons["cat"].click()
    assert shop.said == [
        "Сменить лисёнка на котёнка? Цена: 1000 монет. Останется: 1100 монет.\n"
        "Уровни, навыки, вещи, достижения и серия сохранятся. "
        "Вернуть прежнего питомца можно за ту же цену."
    ]
    assert shop.game.species.id == "cat" and shop.game.look.body == CAT.body
    assert set(shop.species_buttons) == {"fox", "panda"} and shop.db.coins() == 1100
    shop.species_buttons["fox"].click()
    assert shop.game.species.id == "fox" and shop.db.coins() == 100
    assert [kind.id for kind in changes] == ["cat", "fox"]
    assert (shop.game.owned(), shop.db.experience(), shop.db.rules()) == before
    assert not any(button.isEnabled() for button in shop.species_buttons.values())
    assert "не хватает ещё 900" in shop.species_hint.text()


def test_cancel_changes_nothing(shop):
    shop.db.add_coins(1000)
    shop.game.refresh()
    shop.answer = "Отмена"
    shop.species_buttons["cat"].click()
    assert len(shop.said) == 1 and shop.game.species.id == "fox" and shop.db.coins() == 1000


def test_not_during_focus_session(shop, monkeypatch):
    shop.db.add_coins(1000)
    shop.game.refresh()
    shop.focus.start()
    assert not shop.species_buttons["cat"].isEnabled() and "фокус" in shop.species_hint.text()
    shop.focus.stop()
    assert shop.species_buttons["cat"].isEnabled()
    # Сессию начали из трея, пока висел вопрос.
    monkeypatch.setattr(shop, "_confirm", lambda _: shop.focus.start() or True)
    shop.species_buttons["cat"].click()
    assert shop.game.species.id == "fox" and shop.db.coins() == 1000


def test_section_is_hidden_for_the_only_kind(shop):
    alone = InventoryTab(shop.alone)
    assert alone.species_box.isHidden() and not shop.species_box.isHidden()


@each_kind
def test_tray_shows_the_kind(kind):
    tray = Tray(FOX)
    before = tray.icon().pixmap(32).toImage()
    tray.show_species(kind)
    assert tray.toolTip() == kind.title
    assert (tray.icon().pixmap(32).toImage() == before) == (kind is FOX)

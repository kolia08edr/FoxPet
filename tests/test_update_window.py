import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from fox import updater
from fox.core.reminders import Preferences
from fox.core.update import UpdateError
from fox.storage.database import Database
from fox.ui.update_window import UpdateWindow
from fox.update_service import UpdateService, UpdateState
from tests.test_update import answer


class Focus(QObject):
    active_changed = Signal(bool)
    active = False


class Source:
    def __init__(self):
        self.result = answer()

    def latest(self):
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


@pytest.fixture(scope="module")
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(qt, tmp_path, monkeypatch):
    monkeypatch.setattr(updater, "prepare", lambda *args: ["config/balance.toml"])
    monkeypatch.setattr(updater, "launch", lambda *args: None)

    def create(**options):
        options = {"can_install": True, "version": "1.0.0", "root": tmp_path, **options}
        updates = UpdateService(Source(), **options)
        updates.source = updates._source
        window = UpdateWindow(updates, Focus(), QIcon())
        window.restarts = []
        updates.restart_requested.connect(lambda: window.restarts.append(1))
        return updates, window

    return create


def wait(updates, state):
    deadline = time.monotonic() + 5
    while updates.state is not state and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.005)
    assert updates.state is state


def test_nothing_is_requested_without_button(make):
    updates, window = make()
    updates.source.latest = lambda: pytest.fail("запрос без кнопки")
    window.show()
    QApplication.processEvents()
    assert updates.state is UpdateState.IDLE
    window.hide()


def test_found_and_installed(make):
    updates, window = make()
    window.check_button.click()
    assert not window.check_button.isEnabled()
    wait(updates, UpdateState.FOUND)
    assert "1.2.0" in window.status_label.text()
    assert window.notes.toPlainText() == "Новое\nокно"
    window.update_button.click()
    wait(updates, UpdateState.INSTALLING)
    deadline = time.monotonic() + 5
    while not window.restarts and time.monotonic() < deadline:
        QApplication.processEvents()
    assert window.restarts == [1]


def test_long_notes_in_two_languages_can_be_scrolled(make):
    updates, window = make()
    bullets = "\n".join(f"- пункт {i}: " + "длинное описание " * 9 for i in range(12))
    updates.source.result["body"] = f"Русский\n---\n{bullets}\n\nEnglish\n---\n{bullets}"
    updates.check()
    wait(updates, UpdateState.FOUND)
    window.show()
    QApplication.processEvents()
    bar, across = window.notes.verticalScrollBar(), window.notes.horizontalScrollBar()
    assert bar.value() == 0 and bar.maximum() > 0 and across.maximum() == 0
    bar.setValue(bar.maximum())
    updates._show_progress(5)
    assert bar.value() == bar.maximum()  # полоса загрузки не возвращает текст к началу
    window.close()


@pytest.mark.parametrize("version", ["1.2.0", "2.0.0"])
def test_same_or_older_release_is_not_offered(make, version):
    updates, window = make(version=version)
    updates.check()
    wait(updates, UpdateState.LATEST)
    assert "последняя" in window.status_label.text()
    assert window.update_button.isHidden()


def test_error_is_shown_and_can_be_retried(make):
    updates, window = make()
    updates.source.result = UpdateError("Нет связи с GitHub.")
    updates.check()
    wait(updates, UpdateState.IDLE)
    assert window.status_label.text() == "Нет связи с GitHub."
    updates.source.result = answer()
    updates.check()
    wait(updates, UpdateState.FOUND)


def test_sources_cannot_be_updated(make):
    updates, window = make(can_install=False)
    updates.check()
    wait(updates, UpdateState.FOUND)
    assert not window.update_button.isEnabled()
    assert "исходников" in window.note_label.text()
    updates.download()
    assert updates.state is UpdateState.FOUND


def test_focus_session_is_not_interrupted_without_consent(make, monkeypatch):
    updates, window = make()
    window._focus.active = True
    asked = []
    monkeypatch.setattr(window, "_confirm", lambda: asked.append(1) or len(asked) > 1)
    updates.check()
    wait(updates, UpdateState.FOUND)
    assert "прервёт" in window.note_label.text()
    window.update_button.click()
    assert updates.state is UpdateState.FOUND
    window.update_button.click()
    wait(updates, UpdateState.INSTALLING)
    assert len(asked) == 2


def test_focus_started_during_download_stops_install(make, monkeypatch):
    updates, window = make()
    updates.check()
    wait(updates, UpdateState.FOUND)
    monkeypatch.setattr(window, "_confirm", lambda: False)
    updates.download()
    window._focus.active = True
    wait(updates, UpdateState.READY)
    QApplication.processEvents()
    assert updates.state is UpdateState.READY and not window.restarts
    assert "config/balance.toml" in window.note_label.text()


def test_result_after_restart(make, tmp_path):
    (tmp_path / ".update").mkdir()
    updater._write_result(
        tmp_path / ".update", {"ok": True, "to": "1.2.0", "saved": "Мои файлы из версии 1.0.0"},
    )
    updates, window = make()
    assert "1.2.0" in window.status_label.text()
    assert "Мои файлы" in window.status_label.text()
    QApplication.processEvents()
    assert (tmp_path / ".update/started").exists()


def test_preferences_of_newer_version(tmp_path):
    db = Database(tmp_path / "fox.db")
    db._save_setting("preferences", {"from_future": 1})
    assert db.preferences() == Preferences()
    db.close()

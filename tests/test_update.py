import hashlib
import io
import json
import tomllib
from email.message import Message
from urllib.error import HTTPError, URLError
from zipfile import ZipFile, ZipInfo

import pytest

from fox import updater
from fox.core.update import (
    EXE, MANIFEST, Release, UpdateError, archive_files, check_build, check_url, http_error,
    is_newer, parse_release, parse_version, read_manifest, safe_name, write_manifest,
)
from fox.paths import ROOT
from fox.system.github import LATEST, GitHubReleases, _Redirects
from fox.version import VERSION

URL = "https://github.com/kolia08edr/FoxPet/releases/download/v1.2.0/FoxPet-1.2.0.zip"


def answer(**changes):
    asset = {
        "name": "FoxPet-1.2.0.zip", "state": "uploaded", "size": 10,
        "digest": "sha256:" + "a" * 64, "browser_download_url": URL,
    }
    asset.update(changes)
    return {"tag_name": "v1.2.0", "body": "Новое\r\nокно", "assets": [asset]}


def test_version_has_one_source():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = next(p["version"] for p in lock["package"] if p["name"] == "fox-pet")
    assert project["project"]["version"] == locked == VERSION


def test_versions_are_compared_as_numbers():
    assert is_newer("1.10.0", "1.9.9")
    assert not is_newer("1.0.0", "1.0.0") and not is_newer("0.9.9", "1.0.0")
    assert parse_version("v2.0.1") == (2, 0, 1)


@pytest.mark.parametrize("text", ["", None, "1.0", "1.0.0-beta", "1.0.0.0", "../1.0.0", "1.0.0\n"])
def test_bad_versions(text):
    with pytest.raises(UpdateError):
        parse_version(text)


def test_release():
    release = parse_release(answer())
    assert release == Release("1.2.0", "Новое\nокно", URL, 10, "a" * 64)


@pytest.mark.parametrize("changes", [
    {"name": "other.zip"}, {"state": "open"}, {"digest": None}, {"digest": "md5:1"},
    {"size": 0}, {"size": 2**40}, {"size": "10"}, {"size": True},
    {"browser_download_url": "http://github.com/a.zip"},
    {"browser_download_url": "https://github.com.evil.example/a.zip"},
    {"browser_download_url": None},
])
def test_bad_release(changes):
    with pytest.raises(UpdateError):
        parse_release(answer(**changes))


@pytest.mark.parametrize("data", [None, [], {}, {"tag_name": "v1.0.0"}, {"tag_name": 5}])
def test_strange_answer(data):
    with pytest.raises(UpdateError):
        parse_release(data)


@pytest.mark.parametrize("url", [
    "http://github.com/x", "https://example.com/x", "https://github.com@example.com/x",
    "https://user@github.com/x", "https://github.com:8443/x", "file:///C:/x",
    "https://evilgithubusercontent.com/x",
])
def test_foreign_urls(url):
    with pytest.raises(UpdateError):
        check_url(url)
    with pytest.raises(UpdateError):
        _Redirects().redirect_request(None, None, 302, "", {}, url)


def test_github_storage_is_trusted():
    assert check_url("https://release-assets.githubusercontent.com/x?y=1")


@pytest.mark.parametrize("status, headers, body, words", [
    (404, {}, "", "Релизов пока нет"),
    (403, {"x-ratelimit-remaining": "0"}, "", "ограничил"),
    (403, {"retry-after": "60"}, "", "ограничил"),
    (403, {}, "API rate limit exceeded", "ограничил"),
    (429, {}, "", "ограничил"),
    (403, {"x-ratelimit-remaining": "5"}, "", "Нет доступа"),
    (500, {}, "", "500"),
])
def test_http_errors(status, headers, body, words):
    assert words in http_error(status, headers, body)


class Opener:
    def __init__(self, result):
        self.result = result
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        if isinstance(self.result, Exception):
            raise self.result
        return io.BytesIO(self.result)


def test_request_has_nothing_personal():
    opener = Opener(b"{}")
    assert GitHubReleases(opener).latest() == {}
    request = opener.requests[0]
    assert request.full_url == LATEST and request.data is None
    assert {k.lower() for k in request.headers} == {"user-agent", "accept", "x-github-api-version"}
    assert request.get_header("User-agent") == "FoxPet"


def test_network_errors():
    with pytest.raises(UpdateError, match="Нет связи"):
        GitHubReleases(Opener(URLError("нет сети"))).latest()
    with pytest.raises(UpdateError, match="Нет связи"):
        GitHubReleases(Opener(TimeoutError())).latest()
    with pytest.raises(UpdateError, match="непонятный"):
        GitHubReleases(Opener(b"<html>")).latest()
    missing = HTTPError(LATEST, 404, "", Message(), io.BytesIO(b""))
    with pytest.raises(UpdateError, match="Релизов пока нет"):
        GitHubReleases(Opener(missing)).latest()


@pytest.mark.parametrize("name", [
    "", "/a", "../a", "a/../b", "a//b", "a/./b", "C:/a", "a\\b", "a:b", "nul", "CON.txt", "a.", "a ",
])
def test_unsafe_names(name):
    with pytest.raises(UpdateError):
        safe_name(name)


def info(name, mode=0):
    entry = ZipInfo("x")
    entry.filename = name
    entry.external_attr = mode << 16
    return entry


@pytest.mark.parametrize("entries", [
    [info("Other/a")], [info("a")], [info("FoxPet/../../a")],
    [info("FoxPet/a"), info("FoxPet/A")], [info("FoxPet/link", 0o120777)],
])
def test_bad_archives(entries):
    with pytest.raises(UpdateError):
        archive_files(entries)


# --- установка --------------------------------------------------------------


OLD = {
    EXE: "old", "_internal/lib.dll": "old", "_internal/gone/x.dll": "old",
    "config/balance.toml": "old", "config/phrases.toml": "old",
}
NEW = {
    EXE: "new", "_internal/lib.dll": "new", "config/balance.toml": "new",
    "config/phrases.toml": "new", "assets/a.png": "new",
}


def build(folder, files, version):
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    write_manifest(folder, version)
    return folder


def pack(folder):
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        for path in folder.rglob("*"):
            archive.write(path, "FoxPet/" + path.relative_to(folder).as_posix())
    return data.getvalue()


def snapshot(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes()
        for p in folder.rglob("*") if p.is_file() and updater.WORK not in p.parts
    }


class Source:
    def __init__(self, data):
        self.data = data

    def chunks(self, url):
        for start in range(0, len(self.data), 100):
            yield self.data[start:start + 100]


@pytest.fixture
def root(tmp_path):
    return build(tmp_path / "программа", OLD, "1.0.0")


@pytest.fixture
def archive(tmp_path):
    return pack(build(tmp_path / "сборка", NEW, "1.2.0"))


def release(data):
    return Release("1.2.0", "", URL, len(data), hashlib.sha256(data).hexdigest())


def test_prepare(root, archive):
    before = snapshot(root)
    percents = []
    assert updater.prepare(Source(archive), release(archive), root, percents.append) == []
    assert percents[-1] == 100
    assert snapshot(root) == before
    check_build(root / ".update/new", "1.2.0")


def test_prepare_tells_what_user_changed(root, archive):
    (root / "config/balance.toml").write_text("моё", encoding="utf-8")
    (root / "notes.txt").write_text("чужой файл", encoding="utf-8")
    assert updater.prepare(Source(archive), release(archive), root) == ["config/balance.toml"]


@pytest.mark.parametrize("spoil, words", [
    (lambda data: data[:-50], "оборвалась"),
    (lambda data: b"x" + data[1:], "повреждён"),
    (lambda data: data + b"x", "повреждён"),
])
def test_bad_download_changes_nothing(root, archive, spoil, words):
    before = snapshot(root)
    with pytest.raises(UpdateError, match=words):
        updater.prepare(Source(spoil(archive)), release(archive), root)
    assert snapshot(root) == before and not (root / ".update").exists()


def test_cancel(root, archive):
    with pytest.raises(UpdateError, match="отменена"):
        updater.prepare(Source(archive), release(archive), root, cancelled=lambda: True)
    assert not (root / ".update").exists()


def test_not_a_zip_and_wrong_build(root, tmp_path):
    with pytest.raises(UpdateError, match="повреждён"):
        updater.prepare(Source(b"text" * 50), release(b"text" * 50), root)
    data = pack(build(tmp_path / "другая", NEW, "1.1.0"))
    with pytest.raises(UpdateError, match="неправильно"):
        updater.prepare(Source(data), release(data), root)


def test_low_disk(root, archive, monkeypatch):
    usage = type("Usage", (), {"free": 1000})
    monkeypatch.setattr(updater.shutil, "disk_usage", lambda path: usage)
    with pytest.raises(UpdateError, match="не хватает места"):
        updater.prepare(Source(archive), release(archive), root)


def test_folder_without_access(root, archive, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError(13, "нет")

    monkeypatch.setattr(updater.Path, "mkdir", refuse)
    with pytest.raises(UpdateError, match="Нет доступа"):
        updater.prepare(Source(archive), release(archive), root)


@pytest.fixture
def installer(root, archive, monkeypatch):
    """Готовый к замене каталог. started — запущенные после замены программы."""
    updater.prepare(Source(archive), release(archive), root)
    started = []

    class Process:
        def poll(self):
            return None

        kill = wait = lambda self: None

    def start(command, folder):
        started.append((command, (root / EXE).read_text(encoding="utf-8")))
        if installer.works:
            updater.confirm_start(root)
        return Process()

    def installer():
        return updater.main([str(root), "1", "--data-dir", "D:/x"])

    installer.works, installer.started = True, started
    monkeypatch.setattr(updater, "_start", start)
    monkeypatch.setattr(updater, "_wait_exit", lambda pid, ready: ready() or True)
    monkeypatch.setattr(updater, "_wait", lambda done, process, seconds: done())
    return installer


def test_replacement(root, installer):
    (root / "config/balance.toml").write_text("моё", encoding="utf-8")
    (root / "config/phrases.toml").write_text("мои фразы", encoding="utf-8")
    (root / "notes.txt").write_text("чужой файл", encoding="utf-8")
    assert installer() == 0
    files = snapshot(root)
    assert all(files[name] == text.encode() for name, text in NEW.items())
    assert not (root / "_internal/gone").exists()
    assert files["notes.txt"] == "чужой файл".encode()
    result = updater.read_result(root)
    assert result["ok"] and result["to"] == "1.2.0"
    assert files[result["saved"] + "/config/balance.toml"] == "моё".encode()
    assert files[result["saved"] + "/config/phrases.toml"] == "мои фразы".encode()
    assert installer.started == [([root / EXE, "--data-dir", "D:/x"], "new")]
    assert read_manifest(root)[0] == "1.2.0"
    updater.clean(root)
    assert not (root / ".update").exists()


def test_rollback_when_new_version_does_not_start(root, installer):
    (root / "config/balance.toml").write_text("моё", encoding="utf-8")
    before = snapshot(root)
    installer.works = False
    assert installer() == 1
    assert snapshot(root) == before
    assert [text for _, text in installer.started] == ["new", "old"]
    result = updater.read_result(root)
    assert not result["ok"] and "не запустилась" in result["reason"]


@pytest.mark.parametrize("step", range(1, 6))
def test_rollback_when_copy_fails(root, installer, monkeypatch, step):
    before = snapshot(root)
    copy, calls = updater.shutil.copyfile, []

    def broken(source, target, **options):
        calls.append(target)
        if len(calls) == step:
            target.write_text("полфайла", encoding="utf-8")
            raise OSError(28, "нет места")
        return copy(source, target, **options)

    monkeypatch.setattr(updater.shutil, "copyfile", broken)
    assert installer() == 1
    assert snapshot(root) == before
    assert updater.read_result(root)["reason"] == "На диске не хватает места."
    assert [text for _, text in installer.started] == ["old"]


def test_old_files_are_kept_if_rollback_fails(root, installer, archive, monkeypatch):
    installer.works = False
    replace = updater.os.replace

    def busy(source, target):
        if target == root / "_internal/lib.dll":
            raise OSError("занято")
        replace(source, target)

    monkeypatch.setattr(updater.os, "replace", busy)
    installer()
    updater.clean(root)
    assert (root / ".update/old/_internal/lib.dll").read_text(encoding="utf-8") == "old"
    assert (root / EXE).read_text(encoding="utf-8") == "old"
    with pytest.raises(UpdateError, match="заново"):
        updater.prepare(Source(archive), release(archive), root)


def test_nothing_happens_while_old_program_is_open(root, installer, monkeypatch):
    before = snapshot(root)
    monkeypatch.setattr(updater, "_wait_exit", lambda pid, ready: False)
    assert installer() == 1
    assert snapshot(root) == before and not installer.started


def test_result_can_be_broken(root):
    (root / ".update").mkdir()
    (root / ".update/result.json").write_text("[1]", encoding="utf-8")
    assert updater.read_result(root) is None


def test_ordinary_start_is_not_installer():
    assert updater.run_if_asked([]) is None
    assert updater.run_if_asked(["--data-dir", "x"]) is None


def test_manifest_with_escape(root):
    text = json.dumps({"version": "1.0.0", "files": {"../x": "1"}})
    (root / MANIFEST).write_text(text, encoding="utf-8")
    with pytest.raises(UpdateError):
        read_manifest(root)

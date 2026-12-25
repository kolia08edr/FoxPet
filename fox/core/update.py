"""Обновление: версии, описание релиза и проверка файлов. Без Qt, сети и Windows."""

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

PROGRAM = "FoxPet"
EXE = f"{PROGRAM}.exe"
MANIFEST = "files.json"  # список файлов сборки и их SHA-256
MAX_DOWNLOAD = 500 * 2**20
MAX_UNPACKED = 2 * 2**30


class UpdateError(Exception):
    """Текст понятен пользователю."""


# --- версия и релиз ---------------------------------------------------------


def parse_version(text):
    """«v1.2.3» -> (1, 2, 3)"""
    match = re.fullmatch(r"v?(\d{1,6})\.(\d{1,6})\.(\d{1,6})", text or "", re.ASCII)
    if not match:
        raise UpdateError(f"Непонятный номер версии в релизе: {str(text)[:40]!r}.")
    return tuple(int(part) for part in match.groups())


def is_newer(found, current):
    return parse_version(found) > parse_version(current)


@dataclass(frozen=True)
class Release:
    version: str
    notes: str
    url: str
    size: int
    sha256: str


def parse_release(data):
    """data — ответ GitHub на запрос последнего релиза."""
    try:
        version = ".".join(map(str, parse_version(data["tag_name"])))
        name = f"{PROGRAM}-{version}.zip"
        asset = next((a for a in data["assets"] if a["name"] == name), None)
        if asset is None or asset["state"] != "uploaded":
            raise UpdateError(f"В релизе {version} нет файла {name}.")
        digest = re.fullmatch(r"sha256:([0-9a-f]{64})", asset["digest"] or "")
        if not digest:
            raise UpdateError("GitHub не сообщил контрольную сумму файла, обновляться небезопасно.")
        size = asset["size"]
        if type(size) is not int or not 0 < size <= MAX_DOWNLOAD:
            raise UpdateError("У файла обновления неправильный размер.")
        check_url(asset["browser_download_url"])
        notes = (data.get("body") or "").replace("\r\n", "\n").strip()
        return Release(version, notes, asset["browser_download_url"], size, digest[1])
    except (KeyError, TypeError, AttributeError) as error:
        raise UpdateError("GitHub прислал непонятный ответ. Попробуйте позже.") from error


def check_url(url):
    """Файлы берём только с GitHub и только по HTTPS."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    trusted = host in ("github.com", "api.github.com") or host.endswith(".githubusercontent.com")
    if parts.scheme != "https" or not trusted or parts.port not in (None, 443) or parts.username:
        raise UpdateError("Ссылка на обновление ведёт не на GitHub.")
    return url


def http_error(status, headers, body=""):
    """Объясняет отказ GitHub. headers — словарь с именами строчными буквами."""
    limited = (
        headers.get("x-ratelimit-remaining") == "0" or "retry-after" in headers
        or "rate limit" in body.lower()
    )
    if status == 429 or status == 403 and limited:
        return "GitHub временно ограничил число запросов с вашего адреса. Попробуйте через час."
    if status == 404:
        return "Релизов пока нет, или страница программы недоступна."
    if status in (401, 403):
        return "Нет доступа к странице программы на GitHub."
    return f"GitHub ответил ошибкой {status}. Попробуйте позже."


# --- файлы ------------------------------------------------------------------


def safe_name(name):
    """Проверяет относительный путь: он не должен вести за пределы папки."""
    path = PurePosixPath(name)
    parts = name.split("/")
    reserved = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
    if (
        not name or path.is_absolute() or re.search(r'[\\:*?"<>|\x00-\x1f]', name)
        or any(p in ("", ".", "..") or p[-1] in ". " or reserved.fullmatch(p) for p in parts)
    ):
        raise UpdateError("В архиве обновления недопустимое имя файла.")
    return name


def archive_files(infos):
    """{путь внутри папки программы: запись архива}. infos — ZipFile.infolist()."""
    files, seen, total = {}, set(), 0
    for info in infos:
        if info.is_dir():
            safe_name(info.filename.rstrip("/"))
            continue
        name = safe_name(info.filename)
        folder, _, inner = name.partition("/")
        kind = info.external_attr >> 16 & 0o170000
        if folder != PROGRAM or not inner or kind not in (0, 0o100000):
            raise UpdateError("В архиве обновления лишние файлы.")
        if inner.lower() in seen:
            raise UpdateError("В архиве обновления повторяются файлы.")
        seen.add(inner.lower())
        files[inner] = info
        total += info.file_size
    if total > MAX_UNPACKED:
        raise UpdateError("Архив обновления слишком большой.")
    return files


def file_hash(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def write_manifest(folder, version):
    folder = Path(folder)
    files = {
        path.relative_to(folder).as_posix(): file_hash(path)
        for path in sorted(folder.rglob("*")) if path.is_file() and path != folder / MANIFEST
    }
    text = json.dumps({"version": version, "files": files}, ensure_ascii=False, indent=1)
    (folder / MANIFEST).write_text(text, encoding="utf-8")


def read_manifest(folder):
    """(версия, {путь: SHA-256})"""
    try:
        data = json.loads((Path(folder) / MANIFEST).read_text(encoding="utf-8"))
        files = {safe_name(name): str(value) for name, value in data["files"].items()}
        return str(data["version"]), files
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise UpdateError(f"Повреждён список файлов программы {MANIFEST}.") from error


def check_build(folder, version):
    """Распакованная сборка должна в точности совпасть со своим списком файлов."""
    folder = Path(folder)
    found, files = read_manifest(folder)
    real = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    if found != version or EXE not in files or real != set(files) | {MANIFEST}:
        raise UpdateError("Архив обновления собран неправильно.")
    if any(file_hash(folder / name) != value for name, value in files.items()):
        raise UpdateError("Файлы обновления повреждены.")
    return files


def changed_files(root, installed, new):
    """Файлы, которые обновление заменит, хотя их меняли или добавили сами."""
    root = Path(root)
    return sorted(
        name for name in set(installed) | set(new)
        if (root / name).is_file() and file_hash(root / name) != installed.get(name)
    )

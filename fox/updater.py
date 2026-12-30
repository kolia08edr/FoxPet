"""Установка обновления. Без Qt.

1. Работающая программа скачивает новую сборку в .update/new и проверяет её (prepare).
2. Она запускает новую сборку прямо оттуда с ключом --finish-update (launch) и закрывается.
3. Новая сборка ждёт её выхода и заменяет файлы программы (main). Прежние лежат в .update/old,
   пока обновлённая программа не запустится. Если что-то пошло не так, они возвращаются.
"""

import errno
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from fox.core import i18n
from fox.core.i18n import tr
from fox.core.update import (
    EXE, MANIFEST, UpdateError, archive_files, changed_files, check_build, file_hash, read_manifest,
)

FLAG = "--finish-update"
WORK = ".update"
READY, STARTED, RESULT = "ready", "started", "result.json"
SPARE = 50 * 2**20
HIDDEN = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP


def explain(error):
    """Понятный текст для ошибки диска."""
    if isinstance(error, UpdateError):
        return str(error)
    if isinstance(error, OSError):
        if error.errno == errno.ENOSPC or getattr(error, "winerror", None) in (39, 112):
            return tr("update.no_space")
        if isinstance(error, PermissionError):
            return tr("update.locked")
    return tr("update.disk")


# --- в работающей программе -------------------------------------------------


def prepare(source, release, root, progress=lambda percent: None, cancelled=lambda: False):
    """Скачивает и проверяет сборку. Возвращает файлы, изменённые пользователем."""
    root = Path(root)
    work = root / WORK
    try:
        _, installed = read_manifest(root)
        if _unfinished(root):
            raise UpdateError(tr("update.unfinished"))
        clean(root)
        work.mkdir()
        if shutil.disk_usage(root).free < release.size + SPARE:
            raise UpdateError(tr("update.no_space"))
        archive = work / "download.zip"
        _download(source, release, archive, progress, cancelled)
        _unpack(archive, work / "new")
        archive.unlink()
        new = check_build(work / "new", release.version)
        return changed_files(root, installed, new)
    except (UpdateError, OSError, BadZipFile, NotImplementedError, RuntimeError) as error:
        clean(root)
        if isinstance(error, (BadZipFile, NotImplementedError, RuntimeError)):
            raise UpdateError(tr("update.bad_archive")) from error
        raise UpdateError(explain(error)) from error


def _download(source, release, path, progress, cancelled):
    digest, size = hashlib.sha256(), 0
    with open(path, "wb") as file:
        for chunk in source.chunks(release.url):
            if cancelled():
                raise UpdateError(tr("update.cancelled"))
            size += len(chunk)
            if size > release.size:
                break
            digest.update(chunk)
            file.write(chunk)
            progress(size * 100 // release.size)
    if size < release.size:
        raise UpdateError(tr("update.broken_off"))
    if size != release.size or digest.hexdigest() != release.sha256:
        raise UpdateError(tr("update.bad_digest"))


def _unpack(archive, folder):
    with ZipFile(archive) as packed:
        files = archive_files(packed.infolist())
        # Столько же места понадобится ещё раз, когда файлы лягут в папку программы.
        need = 2 * sum(info.file_size for info in files.values()) + SPARE
        if shutil.disk_usage(archive.parent).free < need:
            raise UpdateError(tr("update.no_space"))
        for name, info in files.items():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with packed.open(info) as source, open(target, "wb") as file:
                shutil.copyfileobj(source, file)


def launch(root, arguments=(), timeout=30):
    """Запускает установщик и ждёт, пока он будет готов. После этого пора выходить."""
    root = Path(root)
    work = root / WORK
    command = [work / "new" / EXE, FLAG, root, os.getpid(), *arguments]
    process = None
    try:
        process = _start(command, root)
        if not _wait(lambda: (work / READY).exists(), process, timeout):
            raise UpdateError(tr("update.not_started_old"))
    except (UpdateError, OSError) as error:
        if process and process.poll() is None:
            process.kill()
            process.wait()
        clean(root)
        raise UpdateError(explain(error)) from error


def clean(root):
    """Убирает рабочую папку, но не прежние файлы, если их не удалось вернуть."""
    if not _unfinished(root):
        shutil.rmtree(Path(root) / WORK, ignore_errors=True)


def _unfinished(root):
    old = Path(root) / WORK / "old"
    left = any(path.is_file() for path in old.rglob("*"))
    return left and not (read_result(root) or {}).get("ok")


def read_result(root):
    """Чем закончилось обновление перед этим запуском: словарь или None."""
    try:
        result = json.loads((Path(root) / WORK / RESULT).read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else None
    except (OSError, ValueError):
        return None


def confirm_start(root):
    """Сообщает установщику, что программа запустилась и возвращать прежнюю не нужно."""
    try:
        (Path(root) / WORK / STARTED).touch()
    except OSError:
        pass


# --- в установщике ----------------------------------------------------------


def _use_language(arguments):
    """Сообщения об обновлении — на языке программы. Обновлению это помешать не должно."""
    try:
        from fox.storage.database import stored_language

        folder = (
            Path(arguments[arguments.index("--data-dir") + 1]) if "--data-dir" in arguments
            else Path(os.environ["LOCALAPPDATA"]) / "FoxPet"
        )
        i18n.use(stored_language(folder / "fox.db") or i18n.BASE)
    except Exception:
        i18n.use(i18n.BASE)


def main(arguments):
    """arguments: папка программы, номер её процесса, ключи для запуска после обновления."""
    root, pid, rest = Path(arguments[0]), int(arguments[1]), arguments[2:]
    work = root / WORK
    _use_language(rest)
    if not _wait_exit(pid, lambda: (work / READY).touch()):
        return 1  # прежняя программа не закрылась, ничего не трогаем
    result = {"ok": False, "saved": None}
    replacement = None
    process = None
    try:
        result["from"], installed = read_manifest(root)
        result["to"], new = read_manifest(work / "new")
        replacement = Replacement(root, installed, new, result["from"])
        replacement.run()
        result["ok"] = True
        result["saved"] = replacement.saved.name if replacement.saved else None
        _write_result(work, result)
        process = _start([root / EXE, *rest], root)
        if not _wait(lambda: (work / STARTED).exists(), process, 60):
            raise UpdateError(tr("update.not_started"))
        return 0
    except Exception as error:  # что бы ни случилось, прежняя версия должна вернуться
        if process and process.poll() is None:
            process.kill()
            process.wait()
        if replacement:
            replacement.undo()
        (work / STARTED).unlink(missing_ok=True)
        _write_result(work, {**result, "ok": False, "saved": None, "reason": explain(error)})
        _start([root / EXE, *rest], root)
        return 1


class Replacement:
    """Заменяет только файлы сборки. Посторонние файлы в папке не трогает."""

    def __init__(self, root, installed, new, version):
        self._root = root
        self._work = root / WORK
        self._installed = installed
        self._new = new
        self._version = version
        self._moved = []
        self._created = []
        self.saved = None  # папка с копиями изменённых файлов

    def run(self):
        self._save_changed()
        for name in sorted({*self._installed, *self._new, MANIFEST}):
            if (self._root / name).exists():
                self._move(self._root / name, self._work / "old" / name)
                self._moved.append(name)
        for name in sorted({*self._new, MANIFEST}):
            target = self._root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            self._created.append(name)
            shutil.copyfile(self._work / "new" / name, target)
            if name != MANIFEST and file_hash(target) != self._new[name]:
                raise UpdateError(tr("update.bad_write"))
        self._remove_empty(self._moved)

    def undo(self):
        """Возвращает прежние файлы. Один занятый файл не мешает вернуть остальные."""
        failed = False
        for name in set(self._created) - set(self._moved):
            try:
                _retry(lambda path=self._root / name: path.unlink(missing_ok=True))
            except OSError:
                pass  # лишний новый файл прежней версии не мешает
        for name in self._moved:
            try:
                self._move(self._work / "old" / name, self._root / name)
            except OSError:
                failed = True
        self._remove_empty(self._created)
        if self.saved and not failed:  # изменённые файлы вернулись на место, копии не нужны
            shutil.rmtree(self.saved, ignore_errors=True)
            self.saved = None

    def _save_changed(self):
        changed = changed_files(self._root, self._installed, self._new)
        if not changed:
            return
        name = tr("update.folder", version=self._version)
        number, folder = 1, self._root / name
        while folder.exists():
            number += 1
            folder = self._root / f"{name} ({number})"
        folder.mkdir()
        self.saved = folder
        for name in changed:
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(self._root / name, target)

    @staticmethod
    def _move(source, target):
        target.parent.mkdir(parents=True, exist_ok=True)
        _retry(lambda: os.replace(source, target))

    def _remove_empty(self, names):
        folders = {parent for name in names for parent in (self._root / name).parents}
        inside = [f for f in folders if self._root in f.parents]
        for folder in sorted(inside, key=lambda f: len(f.parts), reverse=True):
            try:
                folder.rmdir()
            except OSError:
                pass  # папка не пустая или уже удалена


def _retry(action, seconds=5):
    """Антивирус может ненадолго занять файл, поэтому пробуем несколько раз."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return action()
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def _start(command, folder):
    # Без этого PyInstaller передал бы новой программе настройки прежней.
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    return subprocess.Popen(
        [str(part) for part in command], cwd=folder, env=environment,
        creationflags=HIDDEN, close_fds=True,
    )


def _wait(done, process, seconds):
    """False, если процесс завершился раньше или время вышло."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if done():
            return True
        if process.poll() is not None:
            return done()
        time.sleep(0.1)
    return False


def _wait_exit(pid, ready, seconds=60):
    import win32api
    import win32con
    import win32event

    # Сначала берём процесс под наблюдение, потом сообщаем о готовности.
    handle = win32api.OpenProcess(win32con.SYNCHRONIZE, False, pid)
    try:
        ready()
        return win32event.WaitForSingleObject(handle, seconds * 1000) == win32event.WAIT_OBJECT_0
    finally:
        handle.Close()


def _write_result(work, result):
    (work / RESULT).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def run_if_asked(arguments=None):
    """Код выхода, если программу запустили как установщик, иначе None."""
    arguments = sys.argv[1:] if arguments is None else arguments
    if arguments[:1] != [FLAG]:
        return None
    return main(arguments[1:])

"""Собирает программу и архив для релиза: python tools/release.py

Результат в release/Релиз <версия>/: FoxPet-<версия>.zip и файл с его SHA-256.
Ничего не публикует. Останавливается, если в файлах нашлись личные данные.
"""

import bz2
import hashlib
import io
import re
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, is_zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fox.core.update import MANIFEST, PROGRAM, check_build
from fox.version import VERSION
from tools import build

RELEASE = ROOT / "release"
PRIVATE_NAMES = re.compile(r"\.(db|db-wal|db-shm|sqlite3?|log|env|pem|key|pfx)$", re.IGNORECASE)
SECRETS = {
    "ключ или токен": re.compile(
        rb"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{50}|sk-ant-[A-Za-z0-9-]{20}"
        rb"|AKIA[0-9A-Z]{16}|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----[\r\n]+[A-Za-z0-9+/=]{40}"
    ),
    "почта": re.compile(
        rb"[a-z0-9._%+-]+@(?:gmail|outlook|hotmail|yahoo|icloud|proton|mail|yandex|ukr)\."
        rb"(?:com|ru|net|me|ua)", re.IGNORECASE,
    ),
}
# Авторы модулей Python подписаны в самом Python, это не личные данные.
AUTHORS = {
    address for module in (io, bz2)
    for address in SECRETS["почта"].findall(Path(module.__file__).read_bytes())
}


def personal(data):
    """Что личного есть в данных. Сами значения не возвращает."""
    found = [what for what, p in SECRETS.items() if set(p.findall(data)) - AUTHORS]
    user, lower = Path.home().name.lower(), data.lower()
    if any(user.encode(code) in lower for code in ("utf-8", "utf-16-le")):
        found.append("имя пользователя Windows")
    return found


def parts(path):
    """(название, содержимое) файла и всего, что упаковано внутри него."""
    data = path.read_bytes()
    yield path.name, data
    if path.name == f"{PROGRAM}.exe":
        from PyInstaller.archive.readers import CArchiveReader

        packed = CArchiveReader(str(path))
        for name, entry in packed.toc.items():
            if entry[-1] == "z":
                modules = packed.open_embedded_archive(name)
                for module in modules.toc:
                    yield f"{path.name}/{module}", modules.extract(module, raw=True) or b""
            else:
                yield f"{path.name}/{name}", packed.extract(name)
    elif is_zipfile(io.BytesIO(data)):
        with ZipFile(io.BytesIO(data)) as packed:
            for name in packed.namelist():
                yield f"{path.name}/{name}", packed.read(name)


def check_personal(folder):
    problems = []
    count = 0
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if PRIVATE_NAMES.search(path.name):
            problems.append(f"{path.relative_to(folder)}: личный файл")
        for name, data in parts(path):
            count += 1
            problems += [f"{path.parent.relative_to(folder) / name}: {w}" for w in personal(data)]
    print(f"Проверка на личные данные: файлов и частей {count}, находок {len(problems)}")
    return problems


def pack(app, target):
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(p for p in app.rglob("*") if p.is_file()):
            archive.write(path, f"{PROGRAM}/{path.relative_to(app).as_posix()}")


def main():
    app = build.main()
    check_build(app, VERSION)
    problems = check_personal(app)
    if problems:
        sys.exit("Архив не собран, сначала уберите:\n" + "\n".join(problems))
    folder = RELEASE / f"Релиз {VERSION}"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{PROGRAM}-{VERSION}.zip"
    pack(app, target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_name(target.name + ".sha256").write_text(
        f"{digest}  {target.name}\n", encoding="ascii", newline="\n",
    )
    print(f"{target}: {target.stat().st_size / 2**20:.0f} МБ, SHA-256 {digest}, {MANIFEST} внутри")


if __name__ == "__main__":
    main()

"""Собирает программу в dist/FoxPet (запускать FoxPet.exe).

Если лисёнок запущен оттуда, dist не меняется, а сборка ложится в build/app/FoxPet.

Запуск: .venv\\Scripts\\python.exe tools\\build.py

config и assets копируются из проекта заново, поэтому свои правки вносите в проект:
изменённые в dist файлы при новой сборке заменятся.
"""

import shutil
import struct
import sys
from pathlib import Path

import PyInstaller.__main__
from PySide6.QtCore import QBuffer, QIODevice, QRect, Qt
from PySide6.QtGui import QImage, QPainter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fox.core.update import write_manifest
from fox.version import VERSION

BUILD, DIST = ROOT / "build", ROOT / "dist"
SPARE = BUILD / "app"
ICON_SIZES = (16, 32, 48, 64, 128, 256)


def png_bytes(image):
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def make_icon(path):
    """Значок .ico со всеми размерами из первого кадра лисёнка."""
    frame = QImage(str(ROOT / "assets" / "sprites" / "stand.png")).copy(QRect(0, 0, 32, 32))
    pictures = []
    for size in ICON_SIZES:
        picture = QImage(size, size, QImage.Format.Format_ARGB32)
        picture.fill(0)
        painter = QPainter(picture)
        mode = (
            Qt.TransformationMode.SmoothTransformation if size < 32
            else Qt.TransformationMode.FastTransformation
        )
        painter.drawImage(0, 0, frame.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, mode))
        painter.end()
        pictures.append(png_bytes(picture))
    offset = 6 + 16 * len(pictures)
    header = struct.pack("<HHH", 0, 1, len(pictures))
    for size, data in zip(ICON_SIZES, pictures):
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(header + b"".join(pictures))


def is_running(exe):
    """Windows не даёт открыть на запись файл запущенной программы."""
    try:
        with exe.open("r+b"):
            return False
    except FileNotFoundError:
        return False
    except PermissionError:
        return True


def main():
    """Собирает программу и возвращает её папку."""
    target = DIST
    if is_running(DIST / "FoxPet" / "FoxPet.exe"):
        target = SPARE
        print(f"Лисёнок запущен из {DIST}, поэтому собираю в {target}")
    app = target / "FoxPet"
    BUILD.mkdir(exist_ok=True)
    make_icon(BUILD / "fox.ico")
    PyInstaller.__main__.run([
        str(ROOT / "FoxPet.spec"), "--noconfirm",
        "--distpath", str(target), "--workpath", str(BUILD),
    ])
    for name in ("config", "assets"):
        shutil.copytree(ROOT / name, app / name)
    write_manifest(app, VERSION)
    size = sum(f.stat().st_size for f in app.rglob("*") if f.is_file())
    print(f"Готово: версия {VERSION}, {app / 'FoxPet.exe'}, вся папка {size / 2**20:.0f} МБ")
    return app


if __name__ == "__main__":
    main()

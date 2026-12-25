"""Запуск вместе с Windows — запись в реестре текущего пользователя."""

import subprocess
import sys
import winreg
from pathlib import Path

from fox.paths import FROZEN, ROOT

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "FoxPet"


def command():
    if FROZEN:  # собранный .exe
        return subprocess.list2cmdline([sys.executable])
    python = Path(sys.executable).with_name("pythonw.exe")  # без окна консоли
    return subprocess.list2cmdline([str(python), str(ROOT / "main.py")])


def is_enabled(key=RUN_KEY):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            return winreg.QueryValueEx(handle, VALUE)[0] == command()
    except FileNotFoundError:
        return False


def set_enabled(enabled, key=RUN_KEY):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as handle:
        if enabled:
            winreg.SetValueEx(handle, VALUE, 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(handle, VALUE)
            except FileNotFoundError:
                pass

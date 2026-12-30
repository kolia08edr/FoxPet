"""Язык, на котором работает Windows."""

import ctypes
import locale


def windows_language():
    """Две буквы, например «ru». Если узнать не удалось, пустая строка."""
    code = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    return locale.windows_locale.get(code, "").split("_")[0]

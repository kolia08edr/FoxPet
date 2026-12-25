"""Активная программа и время без ввода.

Читаются только имя программы, заголовок окна и момент последнего ввода.
Какие клавиши нажаты, что на экране и в буфере обмена, программа не узнаёт.
"""

import os

import psutil
import pywintypes
import win32api
import win32gui
import win32process

from fox.core.tracker import Sample

IGNORED_PROGRAMS = {"LockApp.exe", "LogonUI.exe"}  # экран блокировки
STORE_HOST = "ApplicationFrameHost.exe"  # общая рамка приложений из Microsoft Store


def idle_seconds():
    # Счётчики 32-битные и раз в 49 дней обнуляются, поэтому разность берём по модулю.
    return ((win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF) / 1000


def current_sample(is_excluded):
    """None — считать нечего. У программ-исключений заголовок даже не читается."""
    try:
        hwnd = win32gui.GetForegroundWindow()
        if not hwnd:
            return None
        pid = win32process.GetWindowThreadProcessId(hwnd)[1]
        program = psutil.Process(pid).name()
        if program == STORE_HOST:
            program = _store_program(hwnd, pid) or program
        if pid == os.getpid() or program in IGNORED_PROGRAMS or is_excluded(program):
            return None
        return Sample(program, win32gui.GetWindowText(hwnd), idle_seconds())
    except (pywintypes.error, psutil.Error, ValueError):
        return None  # окно или программа успели закрыться


def _store_program(hwnd, host_pid):
    pids = []

    def collect(child, _):
        pid = win32process.GetWindowThreadProcessId(child)[1]
        if pid != host_pid:
            pids.append(pid)
        return True

    win32gui.EnumChildWindows(hwnd, collect, None)
    return psutil.Process(pids[0]).name() if pids else None

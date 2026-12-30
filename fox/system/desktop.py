"""Что сейчас на рабочем столе: мониторы, окна, курсор. Все координаты — физические пиксели.

Содержимое и заголовки окон здесь не читаются.
"""

import ctypes
import os
import time
from ctypes import wintypes

import pywintypes
import win32api
import win32con
import win32event
import win32gui
import win32process
import winerror

from fox.core.surfaces import Monitor, Rect, WindowInfo

DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
SHELL_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow",
}
IGNORED_EX_STYLES = (
    win32con.WS_EX_TRANSPARENT | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE
)
MIN_WIDTH, MIN_HEIGHT = 160, 80

_dwm_get = ctypes.windll.dwmapi.DwmGetWindowAttribute
_dwm_get.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
_dwm_get.restype = ctypes.c_long
_dpi_get = ctypes.windll.shcore.GetDpiForMonitor
_dpi_get.argtypes = [wintypes.HMONITOR, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
_dpi_get.restype = ctypes.c_long


class _GuiInfo(ctypes.Structure):
    _fields_ = [
        ("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("active", wintypes.HWND),
        ("focus", wintypes.HWND), ("capture", wintypes.HWND), ("menu", wintypes.HWND),
        ("move", wintypes.HWND), ("caret_window", wintypes.HWND), ("caret", wintypes.RECT),
    ]


_gui_info = ctypes.windll.user32.GetGUIThreadInfo
_gui_info.argtypes = [wintypes.DWORD, ctypes.POINTER(_GuiInfo)]
_gui_info.restype = wintypes.BOOL


def monitors():
    result = []
    for handle, _, _ in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(handle)
        result.append(
            Monitor(Rect(*info["Monitor"]), Rect(*info["Work"]), info["Device"], _scale(handle))
        )
    return result


def _scale(monitor):
    x, y = wintypes.UINT(), wintypes.UINT()
    failed = _dpi_get(int(monitor), 0, ctypes.byref(x), ctypes.byref(y))
    return 1.0 if failed else x.value / 96


def windows():
    """Видимые обычные окна чужих программ, от верхнего к нижнему."""
    found = []
    win32gui.EnumWindows(_collect, found)
    return found


def _collect(hwnd, found):
    try:
        info = _describe(hwnd)
    except pywintypes.error:
        return True  # окно успело закрыться
    if info:
        found.append(info)
    return True


def _describe(hwnd):
    if not win32gui.IsWindowVisible(hwnd) or win32gui.IsIconic(hwnd):
        return None
    if win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE) & IGNORED_EX_STYLES:
        return None
    if win32gui.GetClassName(hwnd) in SHELL_CLASSES:
        return None
    cloaked = wintypes.DWORD()  # окна других рабочих столов и спящие приложения
    _dwm_get(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
    if cloaked.value:
        return None
    frame = wintypes.RECT()  # границы без невидимой тени
    if _dwm_get(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(frame), ctypes.sizeof(frame)) == 0:
        rect = Rect(frame.left, frame.top, frame.right, frame.bottom)
    else:
        rect = Rect(*win32gui.GetWindowRect(hwnd))
    if rect.width < MIN_WIDTH or rect.height < MIN_HEIGHT:
        return None
    if win32process.GetWindowThreadProcessId(hwnd)[1] == os.getpid():
        return None
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
    return WindowInfo(
        id=hwnd,
        rect=rect,
        # Программы со своим заголовком (Discord, VS Code) оставляют только рамку.
        has_caption=(
            style & win32con.WS_CAPTION == win32con.WS_CAPTION
            or bool(style & win32con.WS_THICKFRAME)
        ),
        maximized=bool(style & win32con.WS_MAXIMIZE),
    )


class Overview:
    """Одна картина окон на двоих питомцев, чтобы не обходить их дважды."""

    FRESH = 0.4  # столько секунд картина годится второму

    def __init__(self):
        self._seen = None
        self._at = 0.0

    def fresh(self):
        self._seen, self._at = (monitors(), windows()), time.monotonic()
        return self._seen

    def recent(self):
        old = self._seen is None or time.monotonic() - self._at > self.FRESH
        return self.fresh() if old else self._seen


def caret_position():
    """Где мигает место ввода, если программа о нём сообщает. Сам текст не читается."""
    info = _GuiInfo(size=ctypes.sizeof(_GuiInfo))
    if not _gui_info(0, ctypes.byref(info)) or not info.caret_window:
        return None
    point = wintypes.POINT(info.caret.left, info.caret.bottom)
    if not ctypes.windll.user32.ClientToScreen(info.caret_window, ctypes.byref(point)):
        return None
    return point.x, point.y


def cursor_position():
    return win32api.GetCursorPos()


def visible_cursor():
    """Где курсор, или None, если его не видно: например, его спрятала игра."""
    try:
        flags, _, position = win32gui.GetCursorInfo()
    except pywintypes.error:  # экран заблокирован или Windows просит разрешения
        return None
    return position if flags & win32con.CURSOR_SHOWING else None


def window_rect(hwnd):
    return Rect(*win32gui.GetWindowRect(hwnd))


def work_area(x, y):
    """Рабочая область монитора, на котором находится точка."""
    handle = win32api.MonitorFromPoint((x, y), win32con.MONITOR_DEFAULTTONEAREST)
    return Rect(*win32api.GetMonitorInfo(handle)["Work"])


def move_window(hwnd, left, top):
    flags = win32con.SWP_NOSIZE | win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
    win32gui.SetWindowPos(hwnd, 0, left, top, 0, 0, flags)


class SingleInstance:
    """Не даёт запустить второго лисёнка."""

    def __init__(self, name):
        self._mutex = win32event.CreateMutex(None, False, name)
        self.already_running = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS

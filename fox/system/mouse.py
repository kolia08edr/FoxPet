"""Кнопки и колесо мыши, пока питомец играет с курсором.

Windows присылает копии сообщений мыши (Raw Input): сами щелчки и прокрутка идут своим путём,
их нельзя ни задержать, ни изменить. Вне игры программа их не получает.
"""

import ctypes
from ctypes import wintypes

import win32api
import win32con
import win32gui

WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDEV_REMOVE, RIDEV_INPUTSINK = 0x1, 0x100
HWND_MESSAGE = -3
BUTTONS = (
    win32con.VK_LBUTTON, win32con.VK_RBUTTON, win32con.VK_MBUTTON, win32con.VK_XBUTTON1,
    win32con.VK_XBUTTON2,
)


class _Device(ctypes.Structure):
    _fields_ = [
        ("page", wintypes.USHORT), ("usage", wintypes.USHORT), ("flags", wintypes.DWORD),
        ("target", wintypes.HWND),
    ]


class _Header(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD), ("size", wintypes.DWORD), ("device", wintypes.HANDLE),
        ("wparam", wintypes.WPARAM),
    ]


class _Mouse(ctypes.Structure):
    _fields_ = [
        ("header", _Header), ("flags", wintypes.USHORT), ("padding", wintypes.USHORT),
        ("buttons", wintypes.USHORT), ("wheel", wintypes.USHORT), ("raw", wintypes.ULONG),
        ("x", wintypes.LONG), ("y", wintypes.LONG), ("extra", wintypes.ULONG),
    ]


_register = ctypes.windll.user32.RegisterRawInputDevices
_register.argtypes = [ctypes.POINTER(_Device), wintypes.UINT, wintypes.UINT]
_register.restype = wintypes.BOOL
_read = ctypes.windll.user32.GetRawInputData
_read.argtypes = [
    wintypes.LPARAM, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT,
]
_read.restype = wintypes.UINT


def pressed():
    """Нажата ли сейчас какая-нибудь кнопка мыши."""
    return any(win32api.GetAsyncKeyState(button) & 0x8000 for button in BUTTONS)


class MouseWatch:
    """Зовёт used() при каждом нажатии и прокрутке, пока включён. Движение не считается."""

    def __init__(self, used):
        self._used = used
        self._window = None
        self.active = False

    def start(self):
        if self.active:
            return
        if self._window is None:
            window_class = win32gui.WNDCLASS()
            window_class.lpszClassName = f"FoxPetMouse{id(self)}"
            window_class.hInstance = win32api.GetModuleHandle(None)
            window_class.lpfnWndProc = {WM_INPUT: self._input}
            self._window = win32gui.CreateWindow(
                win32gui.RegisterClass(window_class), "", 0, 0, 0, 0, 0, HWND_MESSAGE, 0,
                window_class.hInstance, None,
            )
        self.active = self._listen(RIDEV_INPUTSINK, self._window)

    def stop(self):
        if self.active:
            self._listen(RIDEV_REMOVE, None)
            self.active = False

    @staticmethod
    def _listen(flags, window):
        device = _Device(1, 2, flags, window)  # 1, 2 — это мышь
        return bool(_register(ctypes.byref(device), 1, ctypes.sizeof(device)))

    def _input(self, hwnd, message, wparam, lparam):
        data, size = _Mouse(), wintypes.UINT(ctypes.sizeof(_Mouse))
        read = _read(lparam, RID_INPUT, ctypes.byref(data), ctypes.byref(size), ctypes.sizeof(_Header))
        if self.active and 0 < read <= ctypes.sizeof(_Mouse) and data.header.type == 0:
            if data.buttons:  # нажатие, отпускание или колесо
                self._used()
        return win32gui.DefWindowProc(hwnd, message, wparam, lparam)

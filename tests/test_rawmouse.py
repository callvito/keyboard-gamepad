from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes

import pytest

from keypad.rawmouse import (
    MOUSE_MOVE_ABSOLUTE,
    RAWINPUTDEVICE,
    RAWINPUTHEADER,
    RAWMOUSE,
    RawMouseListener,
    parse_raw_mouse,
)

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def _synthetic_raw_mouse(dx: int, dy: int, absolute: bool = False) -> bytes:
    header = RAWINPUTHEADER()
    header.dwType = 0
    header.dwSize = ctypes.sizeof(RAWINPUTHEADER) + ctypes.sizeof(RAWMOUSE)
    mouse = RAWMOUSE()
    mouse.lLastX = dx
    mouse.lLastY = dy
    mouse.usFlags = MOUSE_MOVE_ABSOLUTE if absolute else 0
    return bytes(header) + bytes(mouse)


def test_structure_sizes_match_win64() -> None:
    assert ctypes.sizeof(RAWINPUTHEADER) == 24
    assert ctypes.sizeof(RAWMOUSE) == 24
    assert ctypes.sizeof(RAWINPUTDEVICE) == 16


def test_parse_relative_mouse() -> None:
    assert parse_raw_mouse(_synthetic_raw_mouse(25, -12)) == (25, -12)


def test_parse_ignores_absolute_zero_and_short_buffers() -> None:
    assert parse_raw_mouse(_synthetic_raw_mouse(5, 5, absolute=True)) is None
    assert parse_raw_mouse(_synthetic_raw_mouse(0, 0)) is None
    assert parse_raw_mouse(b"short") is None


def test_parse_ignores_non_mouse() -> None:
    data = bytearray(_synthetic_raw_mouse(5, 5))
    data[0] = 1
    assert parse_raw_mouse(bytes(data)) is None


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


def test_raw_mouse_listener_receives_sendinput_delta() -> None:
    deltas: list[tuple[int, int]] = []
    received = threading.Event()

    def on_delta(dx: int, dy: int) -> None:
        deltas.append((dx, dy))
        received.set()

    listener = RawMouseListener(on_delta)
    listener.start()
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        user32.SendInput.restype = wintypes.UINT
        event = _INPUT(type=0, u=_INPUTUNION(mi=_MOUSEINPUT(30, 0, 0, 0x0001, 0, 0)))
        assert user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(_INPUT)) == 1
        assert received.wait(1.0), "raw input delta was not received"
        time.sleep(0.05)
        # Other devices (or physical mouse movement) may add events; the injected 30px must arrive.
        assert any(dx >= 20 for dx, _ in deltas)
    finally:
        listener.stop()
    assert listener._hwnd is None

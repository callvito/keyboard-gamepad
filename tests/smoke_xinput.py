"""End-to-end smoke test: launches the app and reads the virtual pad through XInput.

Usage: .venv\\Scripts\\python.exe tests\\smoke_xinput.py
Sends synthetic keyboard/mouse input, so run it only when no other window needs input.
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, OSError):
    pass

user32 = ctypes.WinDLL("user32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t


class XINPUT_GAMEPAD(ctypes.Structure):
    _fields_ = [
        ("wButtons", wintypes.WORD),
        ("bLeftTrigger", wintypes.BYTE),
        ("bRightTrigger", wintypes.BYTE),
        ("sThumbLX", wintypes.SHORT),
        ("sThumbLY", wintypes.SHORT),
        ("sThumbRX", wintypes.SHORT),
        ("sThumbRY", wintypes.SHORT),
    ]


class XINPUT_STATE(ctypes.Structure):
    _fields_ = [("dwPacketNumber", wintypes.DWORD), ("Gamepad", XINPUT_GAMEPAD)]


xinput = None
for dll_name in ("XInput1_4.dll", "XInput1_3.dll", "XInput9_1_0.dll"):
    try:
        xinput = ctypes.WinDLL(dll_name)
        break
    except OSError:
        continue
if xinput is None:
    raise SystemExit("XInput DLL не найдена")
xinput.XInputGetState.argtypes = [wintypes.DWORD, ctypes.POINTER(XINPUT_STATE)]
xinput.XInputGetState.restype = wintypes.DWORD


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT

INPUT_KEYBOARD = 1
INPUT_MOUSE = 0
KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def send_key(vk: int, up: bool = False) -> None:
    inp = INPUT(type=INPUT_KEYBOARD, u=_INPUTUNION(ki=KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, 0)))
    assert user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def tap_key(vk: int, hold: float = 0.15) -> None:
    send_key(vk)
    time.sleep(hold)
    send_key(vk, up=True)


def click_mouse(down: bool) -> None:
    inp = INPUT(
        type=INPUT_MOUSE,
        u=_INPUTUNION(mi=MOUSEINPUT(0, 0, 0, MOUSEEVENTF_LEFTDOWN if down else MOUSEEVENTF_LEFTUP, 0, 0)),
    )
    assert user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def move_mouse(dx: int, dy: int) -> None:
    inp = INPUT(type=INPUT_MOUSE, u=_INPUTUNION(mi=MOUSEINPUT(dx, dy, 0, MOUSEEVENTF_MOVE, 0, 0)))
    assert user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT)) == 1


def connected_slots() -> list[int]:
    slots = []
    state = XINPUT_STATE()
    for slot in range(4):
        if xinput.XInputGetState(slot, ctypes.byref(state)) == 0:
            slots.append(slot)
    return slots


def read_pad(slot: int) -> XINPUT_GAMEPAD:
    state = XINPUT_STATE()
    assert xinput.XInputGetState(slot, ctypes.byref(state)) == 0
    return state.Gamepad


def wait_for(predicate, timeout: float = 2.0, message: str = "condition") -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError(f"timeout waiting for {message}")


def main() -> int:
    before = connected_slots()
    print(f"XInput слоты до запуска: {before}")
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    if len(sys.argv) > 1:
        exe = Path(sys.argv[1]).resolve()
        command = [str(exe)]
        workdir = exe.parent
    else:
        command = [sys.executable, str(ROOT / "main.py")]
        workdir = ROOT
    process = subprocess.Popen(
        command,
        cwd=str(workdir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        new_slots = []
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and not new_slots:
            new_slots = [slot for slot in connected_slots() if slot not in before]
            time.sleep(0.05)
        assert new_slots, f"виртуальный геймпад не появился; вывод:\n{process.stdout.read() if process.poll() is not None else ''}"
        slot = new_slots[0]
        print(f"Виртуальный геймпад найден в XInput слоте {slot}")
        # XInput sees the pad slightly before the keyboard hook is installed.
        time.sleep(0.5)

        # Virtual pad starts neutral.
        wait_for(lambda: (p := read_pad(slot)) and p.sThumbLX == 0 and p.sThumbLY == 0 and p.wButtons == 0, message="neutral start")

        # WASD -> left stick.
        send_key(0x57)  # W
        wait_for(lambda: read_pad(slot).sThumbLY > 30000, message="W -> LY > 0")
        send_key(0x44)  # D
        wait_for(lambda: read_pad(slot).sThumbLX > 30000, message="D -> LX > 0")
        send_key(0x57, up=True)
        send_key(0x44, up=True)
        wait_for(lambda: (p := read_pad(slot)) and abs(p.sThumbLX) < 100 and abs(p.sThumbLY) < 100, message="stick release")

        # Space -> A.
        send_key(0x20)  # Space
        wait_for(lambda: read_pad(slot).wButtons & 0x1000, message="Space -> A")
        send_key(0x20, up=True)
        wait_for(lambda: not (read_pad(slot).wButtons & 0x1000), message="A release")

        # Mouse left button -> right trigger.
        click_mouse(True)
        wait_for(lambda: read_pad(slot).bRightTrigger == 255, message="LMB -> RT")
        click_mouse(False)
        wait_for(lambda: read_pad(slot).bRightTrigger == 0, message="RT release")

        # Raw mouse delta -> right stick, then auto-decay.
        move_mouse(200, 0)
        wait_for(lambda: read_pad(slot).sThumbRX > 8000, message="mouse -> RX > 0")
        wait_for(lambda: abs(read_pad(slot).sThumbRX) < 1500, timeout=2.0, message="RX decay")

        # F8 pauses everything, F8 resumes.
        tap_key(0x77)  # F8
        send_key(0x57)  # W
        time.sleep(0.25)
        paused = read_pad(slot)
        assert abs(paused.sThumbLX) < 100 and abs(paused.sThumbLY) < 100, f"not neutral while paused: {paused.sThumbLX},{paused.sThumbLY}"
        send_key(0x57, up=True)
        tap_key(0x77)  # F8
        time.sleep(0.2)
        assert abs(read_pad(slot).sThumbLY) < 100, "still paused after second F8"

        # F9 exits and detaches the virtual pad.
        send_key(0x78)  # F9
        time.sleep(0.1)
        send_key(0x78, up=True)
        try:
            process.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            process.terminate()
            raise AssertionError("app did not exit on F9")
        assert process.returncode == 0, f"exit code {process.returncode}"
        wait_for(lambda: slot not in connected_slots(), timeout=3.0, message="virtual pad detach")
        print("E2E PASS: подключение, WASD, кнопки, мышь, пауза, выход, отключение")
        return 0
    finally:
        if process.poll() is None:
            # PyInstaller onefile has a parent and child process; /T kills both so stdout closes.
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(process.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
        output = process.stdout.read() if process.stdout else ""
        if output:
            print("--- вывод приложения ---")
            print(output.rstrip())


if __name__ == "__main__":
    raise SystemExit(main())

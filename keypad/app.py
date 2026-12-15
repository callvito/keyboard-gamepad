from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from pynput import keyboard, mouse

from .mapper import GamepadState, InputMapper
from .rawmouse import RawMouseListener

LOOP_HZ = 125.0
LOOP_PERIOD = 1.0 / LOOP_HZ

BUTTON_ACTIONS = (
    "A",
    "B",
    "X",
    "Y",
    "LB",
    "RB",
    "BACK",
    "START",
    "GUIDE",
    "L3",
    "R3",
    "DPAD_UP",
    "DPAD_DOWN",
    "DPAD_LEFT",
    "DPAD_RIGHT",
)


VK_NAMES = {
    0x08: "backspace",
    0x09: "tab",
    0x0D: "enter",
    0x13: "pause",
    0x14: "caps_lock",
    0x1B: "esc",
    0x20: "space",
    0x21: "page_up",
    0x22: "page_down",
    0x23: "end",
    0x24: "home",
    0x25: "left",
    0x26: "up",
    0x27: "right",
    0x28: "down",
    0x2C: "print_screen",
    0x2D: "insert",
    0x2E: "delete",
    0x5D: "menu",
    0x90: "num_lock",
    0x91: "scroll_lock",
    0xBA: ";",
    0xBB: "=",
    0xBC: ",",
    0xBD: "-",
    0xBE: ".",
    0xBF: "/",
    0xC0: "`",
    0xDB: "[",
    0xDC: "\\",
    0xDD: "]",
    0xDE: "'",
}


def key_name(key: Any) -> str | None:
    """Canonical name by physical key position, independent of Windows keyboard layout."""
    if isinstance(key, keyboard.Key):
        return key.name
    if isinstance(key, keyboard.KeyCode):
        vk = getattr(key, "vk", None)
        if vk is not None:
            if 0x41 <= vk <= 0x5A:  # A-Z
                return chr(vk + 0x20)
            if 0x30 <= vk <= 0x39:  # 0-9
                return chr(vk)
            if 0x60 <= vk <= 0x69:  # numpad 0-9
                return f"num{vk - 0x60}"
            if 0x70 <= vk <= 0x87:  # F1-F24
                return f"f{vk - 0x6F}"
            if vk in VK_NAMES:
                return VK_NAMES[vk]
        if key.char is not None:
            return key.char
    return None


def describe_mapping(config: dict[str, Any]) -> list[str]:
    lines = []
    left = config["left_stick"]
    lines.append(
        "Левая палочка: "
        + ", ".join(f"{direction}={left[direction] or '-'}" for direction in ("up", "down", "left", "right"))
    )
    dpad = config["dpad"]
    lines.append(
        "D-pad: "
        + ", ".join(f"{direction}={dpad[direction] or '-'}" for direction in ("up", "down", "left", "right"))
    )
    if config["buttons"]:
        lines.append("Кнопки: " + ", ".join(f"{key}={action}" for key, action in config["buttons"].items()))
    if config["mouse_buttons"]:
        lines.append(
            "Кнопки мыши: " + ", ".join(f"{button}={action}" for button, action in config["mouse_buttons"].items())
        )
    if config["mouse_to_right_stick"]:
        lines.append(
            f"Мышь -> правая палочка: чувствительность={config['mouse_sensitivity']}, "
            f"затухание={config['mouse_decay_ms']} мс"
        )
    else:
        lines.append("Мышь -> правая палочка: выключено")
    return lines


class GamepadApp:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.mapper = InputMapper(config)
        self._stop = threading.Event()
        self._gamepad = None
        self._button_enum: dict[str, Any] = {}
        self._keyboard_listener: keyboard.Listener | None = None
        self._mouse_listener: mouse.Listener | None = None
        self._raw_mouse: RawMouseListener | None = None

    def run(self) -> int:
        try:
            self._connect_gamepad()
        except Exception as exc:  # noqa: BLE001 - actionable message for missing driver
            print(f"Не удалось подключить виртуальный геймпад: {exc}", flush=True)
            print("Проверьте, что драйвер ViGEmBus установлен и служба ViGEmBus запущена.", flush=True)
            return 1

        print("Виртуальный геймпад Xbox 360 подключён.", flush=True)
        for line in describe_mapping(self.config):
            print(line, flush=True)
        print(
            f"{self.config['toggle_key'].upper()} — пауза/возобновление, "
            f"{self.config['quit_key'].upper()} — выход.",
            flush=True,
        )

        try:
            self._start_listeners()
            self._loop()
        except KeyboardInterrupt:
            print("\nОстановка по Ctrl+C.", flush=True)
        except Exception as exc:  # noqa: BLE001 - keep cleanup paths predictable
            print(f"Ошибка: {exc}", flush=True)
            return 1
        finally:
            self._shutdown()
        print("Выход. Виртуальный геймпад отключён.", flush=True)
        return 0

    def _connect_gamepad(self) -> None:
        import vgamepad as vg  # imported lazily: import fails when ViGEmBus is absent

        self._button_enum = {
            "A": vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            "B": vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
            "X": vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
            "Y": vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
            "LB": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
            "RB": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
            "BACK": vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
            "START": vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
            "GUIDE": vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
            "L3": vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
            "R3": vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
            "DPAD_UP": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
            "DPAD_DOWN": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
            "DPAD_LEFT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
            "DPAD_RIGHT": vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
        }
        self._gamepad = vg.VX360Gamepad()
        self._gamepad.reset()
        self._gamepad.update()

    def _start_listeners(self) -> None:
        self._raw_mouse = RawMouseListener(self.mapper.mouse_move)
        try:
            self._raw_mouse.start()
        except Exception as exc:  # noqa: BLE001 - keyboard and buttons still work without raw mouse
            self._raw_mouse = None
            print(f"Внимание: Raw Input мыши недоступен ({exc}). Правая палочка мышью не управляется.", flush=True)

        self._keyboard_listener = keyboard.Listener(on_press=self._on_key_press, on_release=self._on_key_release)
        self._mouse_listener = mouse.Listener(on_click=self._on_click)
        self._keyboard_listener.start()
        self._mouse_listener.start()

    def _on_key_press(self, key: Any) -> bool | None:
        event = self.mapper.key_press(key_name(key))
        if event == "toggle":
            state = "ВКЛ" if self.mapper.enabled else "ПАУЗА"
            print(f"[{state}] {self.config['toggle_key'].upper()}", flush=True)
        elif event == "quit":
            self._stop.set()
            return False
        return None

    def _on_key_release(self, key: Any) -> None:
        self.mapper.key_release(key_name(key))

    def _on_click(self, _x: int, _y: int, button: Any, pressed: bool) -> None:
        name = getattr(button, "name", None) or str(button)
        if pressed:
            self.mapper.mouse_press(name)
        else:
            self.mapper.mouse_release(name)

    def _loop(self) -> None:
        last = time.perf_counter()
        while not self._stop.is_set():
            now = time.perf_counter()
            dt_ms = min((now - last) * 1000.0, 100.0)
            last = now
            state = self.mapper.snapshot(dt_ms)
            self._apply(state)
            elapsed = time.perf_counter() - now
            if elapsed < LOOP_PERIOD:
                time.sleep(LOOP_PERIOD - elapsed)

    def _apply(self, state: GamepadState) -> None:
        pad = self._gamepad
        if pad is None:
            return
        pad.left_joystick(int(round(state.left_x * 32767)), int(round(state.left_y * 32767)))
        pad.right_joystick(int(round(state.right_x * 32767)), int(round(state.right_y * 32767)))
        pad.left_trigger(state.left_trigger)
        pad.right_trigger(state.right_trigger)
        for action, button in self._button_enum.items():
            if action in state.buttons:
                pad.press_button(button)
            else:
                pad.release_button(button)
        pad.update()

    def _shutdown(self) -> None:
        if self._keyboard_listener is not None:
            self._keyboard_listener.stop()
        if self._mouse_listener is not None:
            self._mouse_listener.stop()
        if self._raw_mouse is not None:
            self._raw_mouse.stop()
        pad = self._gamepad
        if pad is not None:
            try:
                pad.reset()
                pad.update()
            except Exception:  # noqa: BLE001 - best-effort neutral report on exit
                pass
            self._gamepad = None
        for listener in (self._keyboard_listener, self._mouse_listener):
            if listener is not None and listener.is_alive():
                listener.join(timeout=1.0)

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from typing import Any

from .config import BUTTON_ACTIONS


@dataclass(frozen=True)
class GamepadState:
    left_x: float = 0.0
    left_y: float = 0.0
    right_x: float = 0.0
    right_y: float = 0.0
    left_trigger: int = 0
    right_trigger: int = 0
    buttons: frozenset[str] = field(default_factory=frozenset)


NEUTRAL_STATE = GamepadState()
STICK_DEADZONE = 0.05
STICK_EPSILON = 0.001


def canonical_key(name: str | None) -> str | None:
    if name is None:
        return None
    if name == " ":
        return "space"
    value = name.strip()
    return value.lower() or None


def _clamp(value: float, low: float = -1.0, high: float = 1.0) -> float:
    return low if value < low else high if value > high else value


class InputMapper:
    """Thread-safe keyboard/mouse state -> Xbox 360 state."""

    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.toggle_key = config["toggle_key"]
        self.quit_key = config["quit_key"]
        self._lock = threading.Lock()
        self._keys: set[str] = set()
        self._mouse_buttons: set[str] = set()
        self._pending_dx = 0.0
        self._pending_dy = 0.0
        self._right_x = 0.0
        self._right_y = 0.0
        self.enabled = True

    # --- input events (listener threads) ---

    def key_press(self, raw_name: str | None) -> str | None:
        name = canonical_key(raw_name)
        if not name:
            return None
        with self._lock:
            if name == self.toggle_key:
                self.enabled = not self.enabled
                if not self.enabled:
                    self._reset_mouse_stick()
                return "toggle"
            if name == self.quit_key:
                return "quit"
            self._keys.add(name)
        return None

    def key_release(self, raw_name: str | None) -> None:
        name = canonical_key(raw_name)
        if not name:
            return
        with self._lock:
            self._keys.discard(name)

    def mouse_press(self, raw_name: str | None) -> None:
        name = canonical_key(raw_name)
        if not name:
            return
        with self._lock:
            self._mouse_buttons.add(name)

    def mouse_release(self, raw_name: str | None) -> None:
        name = canonical_key(raw_name)
        if not name:
            return
        with self._lock:
            self._mouse_buttons.discard(name)

    def mouse_move(self, dx: float, dy: float) -> None:
        if not dx and not dy:
            return
        with self._lock:
            if not self.enabled or not self.config["mouse_to_right_stick"]:
                return
            self._pending_dx += dx
            self._pending_dy += dy

    # --- frame snapshot (main loop) ---

    def snapshot(self, dt_ms: float) -> GamepadState:
        with self._lock:
            if not self.enabled:
                self._reset_mouse_stick()
                return NEUTRAL_STATE

            left_x, left_y = self._axis("left_stick")
            buttons = self._active_actions()
            left_trigger, right_trigger = self._triggers(buttons)
            button_set = frozenset(action for action in buttons if action in BUTTON_ACTIONS)
            right_x, right_y = self._update_right_stick(max(dt_ms, 0.0))
            return GamepadState(
                left_x=left_x,
                left_y=left_y,
                right_x=right_x,
                right_y=right_y,
                left_trigger=left_trigger,
                right_trigger=right_trigger,
                buttons=button_set,
            )

    # --- internals (caller holds lock) ---

    def _reset_mouse_stick(self) -> None:
        self._pending_dx = 0.0
        self._pending_dy = 0.0
        self._right_x = 0.0
        self._right_y = 0.0

    def _axis(self, section_name: str) -> tuple[float, float]:
        section = self.config[section_name]
        x = float(bool(section["right"]) and section["right"] in self._keys) - float(
            bool(section["left"]) and section["left"] in self._keys
        )
        y = float(bool(section["up"]) and section["up"] in self._keys) - float(
            bool(section["down"]) and section["down"] in self._keys
        )
        return x, y

    def _active_actions(self) -> set[str]:
        actions = {
            action
            for key in self._keys
            if (action := self.config["buttons"].get(key))
        }
        actions.update(
            action
            for button in self._mouse_buttons
            if (action := self.config["mouse_buttons"].get(button))
        )
        dpad = self.config["dpad"]
        for direction in ("up", "down", "left", "right"):
            key = dpad[direction]
            if key and key in self._keys:
                actions.add("DPAD_" + direction.upper())
        return actions

    @staticmethod
    def _triggers(actions: set[str]) -> tuple[int, int]:
        left = 255 if "LT" in actions else 0
        right = 255 if "RT" in actions else 0
        return left, right

    def _update_right_stick(self, dt_ms: float) -> tuple[float, float]:
        if not self.config["mouse_to_right_stick"]:
            self._right_x = 0.0
            self._right_y = 0.0
            return 0.0, 0.0

        dx, dy = self._pending_dx, self._pending_dy
        self._pending_dx = 0.0
        self._pending_dy = 0.0
        factor = math.exp(-dt_ms / float(self.config["mouse_decay_ms"]))
        self._right_x *= factor
        self._right_y *= factor
        if dx or dy:
            sensitivity = float(self.config["mouse_sensitivity"])
            sign = 1.0 if self.config["mouse_invert_y"] else -1.0
            self._right_x = _clamp(self._right_x + dx * sensitivity)
            self._right_y = _clamp(self._right_y + sign * dy * sensitivity)
        if abs(self._right_x) < STICK_EPSILON:
            self._right_x = 0.0
        if abs(self._right_y) < STICK_EPSILON:
            self._right_y = 0.0
        out_x = 0.0 if abs(self._right_x) < STICK_DEADZONE else self._right_x
        out_y = 0.0 if abs(self._right_y) < STICK_DEADZONE else self._right_y
        return out_x, out_y

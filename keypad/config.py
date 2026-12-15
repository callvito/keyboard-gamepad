from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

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
TRIGGER_ACTIONS = ("LT", "RT")
VALID_ACTIONS = frozenset(BUTTON_ACTIONS + TRIGGER_ACTIONS)

DEFAULT_CONFIG: dict[str, Any] = {
    "toggle_key": "f8",
    "quit_key": "f9",
    "mouse_to_right_stick": True,
    "mouse_sensitivity": 0.005,
    "mouse_decay_ms": 70,
    "mouse_invert_y": False,
    "left_stick": {"up": "w", "down": "s", "left": "a", "right": "d"},
    "dpad": {"up": "up", "down": "down", "left": "left", "right": "right"},
    "buttons": {
        "space": "A",
        "e": "B",
        "r": "X",
        "f": "Y",
        "q": "LB",
        "g": "RB",
        "1": "BACK",
        "2": "START",
        "3": "GUIDE",
        "4": "L3",
        "5": "R3",
    },
    "mouse_buttons": {"left": "RT", "right": "LT", "middle": "R3"},
}


class ConfigError(ValueError):
    pass


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _normalize_name(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ConfigError(f"ожидалась строка с именем клавиши, получено: {value!r}")
    name = value.strip()
    if name == " ":
        return "space"
    return name.lower() or None


def _require_bool(cfg: dict[str, Any], key: str) -> None:
    if not isinstance(cfg[key], bool):
        raise ConfigError(f"{key}: ожидалось true/false")


def _require_number(cfg: dict[str, Any], key: str, minimum: float, maximum: float) -> None:
    value = cfg[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key}: ожидалось число")
    if not minimum <= float(value) <= maximum:
        raise ConfigError(f"{key}: допустимо от {minimum} до {maximum}")


def _validate_axis_section(section: dict[str, Any], name: str) -> dict[str, str]:
    if not isinstance(section, dict):
        raise ConfigError(f"{name}: ожидался объект")
    unknown = set(section) - {"up", "down", "left", "right"}
    if unknown:
        raise ConfigError(f"{name}: неизвестные направления {sorted(unknown)}")
    return {direction: _normalize_name(section.get(direction)) or "" for direction in ("up", "down", "left", "right")}


def _validate_action_map(section: dict[str, Any], name: str) -> dict[str, str]:
    if not isinstance(section, dict):
        raise ConfigError(f"{name}: ожидался объект")
    result: dict[str, str] = {}
    for raw_key, raw_action in section.items():
        key = _normalize_name(raw_key)
        if not key:
            continue
        if raw_action is None or raw_action == "":
            continue
        if not isinstance(raw_action, str):
            raise ConfigError(f"{name}.{raw_key}: действие должно быть строкой")
        action = raw_action.strip().upper()
        if action not in VALID_ACTIONS:
            raise ConfigError(
                f"{name}.{raw_key}: неизвестное действие {raw_action!r}; "
                f"допустимо: {', '.join(BUTTON_ACTIONS + TRIGGER_ACTIONS)}"
            )
        result[key] = action
    return result


def normalize_config(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError("корень config.json должен быть объектом")
    cfg = _merge(DEFAULT_CONFIG, raw)

    toggle_key = _normalize_name(cfg["toggle_key"])
    quit_key = _normalize_name(cfg["quit_key"])
    if not toggle_key:
        raise ConfigError("toggle_key не должен быть пустым")
    if not quit_key:
        raise ConfigError("quit_key не должен быть пустым")
    if toggle_key == quit_key:
        raise ConfigError("toggle_key и quit_key должны различаться")
    cfg["toggle_key"] = toggle_key
    cfg["quit_key"] = quit_key

    for key in ("mouse_to_right_stick", "mouse_invert_y"):
        _require_bool(cfg, key)
    _require_number(cfg, "mouse_sensitivity", 0.0001, 1.0)
    _require_number(cfg, "mouse_decay_ms", 1, 5000)

    cfg["left_stick"] = _validate_axis_section(cfg["left_stick"], "left_stick")
    dpad = _validate_axis_section(cfg["dpad"], "dpad")
    cfg["dpad"] = {
        "up": dpad["up"],
        "down": dpad["down"],
        "left": dpad["left"],
        "right": dpad["right"],
    }
    cfg["buttons"] = _validate_action_map(cfg["buttons"], "buttons")
    cfg["mouse_buttons"] = _validate_action_map(cfg["mouse_buttons"], "mouse_buttons")
    return cfg


def load_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        path.write_text(json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return normalize_config({})
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path.name}: некорректный JSON ({exc})") from exc
    return normalize_config(raw)

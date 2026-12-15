from __future__ import annotations

import json
from pathlib import Path

import pytest

from keypad.config import ConfigError, DEFAULT_CONFIG, load_config, normalize_config


def test_defaults_are_valid() -> None:
    cfg = normalize_config({})
    assert cfg["toggle_key"] == "f8"
    assert cfg["quit_key"] == "f9"
    assert cfg["buttons"]["space"] == "A"
    assert cfg["mouse_buttons"]["left"] == "RT"


def test_partial_override_merges_defaults() -> None:
    cfg = normalize_config({"buttons": {"enter": "A"}, "mouse_sensitivity": 0.01})
    assert cfg["buttons"]["space"] == "A"
    assert cfg["buttons"]["enter"] == "A"
    assert cfg["mouse_sensitivity"] == 0.01
    assert cfg["mouse_decay_ms"] == DEFAULT_CONFIG["mouse_decay_ms"]


def test_null_removes_binding() -> None:
    cfg = normalize_config({"buttons": {"space": None}})
    assert "space" not in cfg["buttons"]
    assert cfg["buttons"]["e"] == "B"


def test_unknown_action_is_rejected() -> None:
    with pytest.raises(ConfigError, match="неизвестное действие"):
        normalize_config({"buttons": {"space": "JUMP"}})


@pytest.mark.parametrize("key", ["mouse_sensitivity", "mouse_decay_ms"])
def test_non_positive_mouse_values_rejected(key: str) -> None:
    with pytest.raises(ConfigError):
        normalize_config({key: 0})


def test_boolean_is_not_a_number() -> None:
    with pytest.raises(ConfigError):
        normalize_config({"mouse_sensitivity": True})


def test_same_toggle_and_quit_rejected() -> None:
    with pytest.raises(ConfigError, match="различаться"):
        normalize_config({"toggle_key": "f8", "quit_key": "F8"})


def test_load_config_creates_default_file(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    cfg = load_config(path)
    assert path.exists()
    assert cfg["toggle_key"] == "f8"
    assert json.loads(path.read_text(encoding="utf-8"))["left_stick"]["up"] == "w"


def test_load_config_reads_utf8_bom_and_comments_free_json(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text('{"toggle_key": "f10"}', encoding="utf-8-sig")
    assert load_config(path)["toggle_key"] == "f10"


def test_load_config_reports_bad_json(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{bad", encoding="utf-8")
    with pytest.raises(ConfigError, match="некорректный JSON"):
        load_config(path)

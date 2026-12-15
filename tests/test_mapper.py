from __future__ import annotations

import math

import pytest

from keypad.config import normalize_config
from keypad.mapper import InputMapper, canonical_key


@pytest.fixture
def mapper() -> InputMapper:
    return InputMapper(normalize_config({}))


def test_canonical_key() -> None:
    assert canonical_key(" W ") == "w"
    assert canonical_key(" ") == "space"
    assert canonical_key(None) is None
    assert canonical_key("") is None


def test_left_stick_axes_and_release(mapper: InputMapper) -> None:
    assert mapper.key_press("w") is None
    assert mapper.snapshot(8).left_y == pytest.approx(1.0)
    assert mapper.key_press("d") is None
    state = mapper.snapshot(8)
    assert (state.left_x, state.left_y) == pytest.approx((1.0, 1.0))
    mapper.key_release("w")
    mapper.key_release("d")
    state = mapper.snapshot(8)
    assert (state.left_x, state.left_y) == (0.0, 0.0)


def test_opposite_keys_cancel(mapper: InputMapper) -> None:
    mapper.key_press("a")
    mapper.key_press("d")
    assert mapper.snapshot(8).left_x == 0.0


def test_arrow_keys_are_dpad(mapper: InputMapper) -> None:
    mapper.key_press("up")
    mapper.key_press("left")
    state = mapper.snapshot(8)
    assert state.buttons == frozenset({"DPAD_UP", "DPAD_LEFT"})
    assert state.left_x == 0.0 and state.left_y == 0.0


def test_keyboard_buttons(mapper: InputMapper) -> None:
    for key in ("space", "e", "r", "f", "q", "g", "1", "2", "3", "4", "5"):
        mapper.key_press(key)
    state = mapper.snapshot(8)
    assert state.buttons == frozenset(
        {"A", "B", "X", "Y", "LB", "RB", "BACK", "START", "GUIDE", "L3", "R3"}
    )
    assert state.left_trigger == 0 and state.right_trigger == 0


def test_mouse_buttons_are_triggers_and_r3(mapper: InputMapper) -> None:
    mapper.mouse_press("left")
    mapper.mouse_press("right")
    mapper.mouse_press("middle")
    state = mapper.snapshot(8)
    assert state.right_trigger == 255
    assert state.left_trigger == 255
    assert state.buttons == frozenset({"R3"})
    mapper.mouse_release("left")
    mapper.mouse_release("right")
    mapper.mouse_release("middle")
    state = mapper.snapshot(8)
    assert state.left_trigger == 0 and state.right_trigger == 0
    assert state.buttons == frozenset()


def test_mouse_move_drives_right_stick_and_decays(mapper: InputMapper) -> None:
    mapper.mouse_move(100, -50)
    state = mapper.snapshot(8)
    assert state.right_x == pytest.approx(0.5)
    assert state.right_y == pytest.approx(0.25)
    state = mapper.snapshot(700)
    assert state.right_x == 0.0 and state.right_y == 0.0


def test_mouse_clamps_to_full_deflection(mapper: InputMapper) -> None:
    mapper.mouse_move(100_000, -100_000)
    state = mapper.snapshot(8)
    assert (state.right_x, state.right_y) == (1.0, 1.0)


def test_mouse_invert_y() -> None:
    mapper = InputMapper(normalize_config({"mouse_invert_y": True}))
    mapper.mouse_move(0, 100)
    assert mapper.snapshot(8).right_y == pytest.approx(0.5)


def test_mouse_stick_can_be_disabled() -> None:
    mapper = InputMapper(normalize_config({"mouse_to_right_stick": False}))
    mapper.mouse_move(100, 100)
    state = mapper.snapshot(8)
    assert (state.right_x, state.right_y) == (0.0, 0.0)
    mapper.mouse_press("left")
    assert mapper.snapshot(8).right_trigger == 255


def test_toggle_pauses_and_resumes_without_losing_held_keys(mapper: InputMapper) -> None:
    mapper.key_press("w")
    mapper.mouse_press("left")
    mapper.mouse_move(100, 0)
    assert mapper.snapshot(8).left_y == 1.0

    assert mapper.key_press("f8") == "toggle"
    assert mapper.enabled is False
    paused = mapper.snapshot(8)
    assert paused.left_y == 0.0 and paused.right_x == 0.0 and paused.right_trigger == 0
    assert paused.buttons == frozenset()

    mapper.mouse_move(100, 0)
    mapper.key_press("e")
    assert mapper.snapshot(8).left_y == 0.0

    assert mapper.key_press("f8") == "toggle"
    assert mapper.enabled is True
    resumed = mapper.snapshot(8)
    assert resumed.left_y == 1.0
    assert resumed.buttons == frozenset({"B"})
    assert resumed.right_trigger == 255
    assert resumed.right_x == 0.0


def test_quit_key_returns_quit_and_is_not_a_button(mapper: InputMapper) -> None:
    assert mapper.key_press("f9") == "quit"
    state = mapper.snapshot(8)
    assert state.buttons == frozenset()


def test_unknown_keys_ignored(mapper: InputMapper) -> None:
    assert mapper.key_press("z") is None
    assert mapper.key_press(None) is None
    mapper.key_release(None)
    assert mapper.snapshot(8).buttons == frozenset()


def test_snapshot_decay_uses_configured_rate() -> None:
    mapper = InputMapper(normalize_config({"mouse_sensitivity": 0.01, "mouse_decay_ms": 100}))
    mapper.mouse_move(100, 0)
    assert mapper.snapshot(10).right_x == pytest.approx(1.0)
    mapper.mouse_move(50, 0)
    # Already at full deflection while moving; clamping still applies.
    assert mapper.snapshot(10).right_x == pytest.approx(1.0)
    assert mapper.snapshot(100).right_x == pytest.approx(math.exp(-1.0))


def test_small_continuous_mouse_jitter_does_not_accumulate() -> None:
    mapper = InputMapper(normalize_config({}))
    values = []
    for _ in range(2000):
        mapper.mouse_move(1, 0)
        values.append(mapper.snapshot(8).right_x)
    assert max(values) == 0.0
    assert mapper._right_x < 0.05


def test_constant_mouse_motion_is_bounded_not_accumulated() -> None:
    mapper = InputMapper(normalize_config({}))
    values = []
    for _ in range(2000):
        mapper.mouse_move(2, 0)
        values.append(mapper.snapshot(8).right_x)
    assert 0.05 < values[-1] < 0.12
    assert max(values) == pytest.approx(values[-1], rel=0.05)


def test_slow_sustained_movement_reaches_the_stick() -> None:
    mapper = InputMapper(normalize_config({}))
    values = []
    for _ in range(500):
        mapper.mouse_move(4, 0)
        values.append(mapper.snapshot(8).right_x)
    assert 0.1 < values[-1] < 0.3
    assert max(values) == pytest.approx(values[-1], rel=0.05)


def test_single_pixel_jitter_is_ignored() -> None:
    mapper = InputMapper(normalize_config({}))
    mapper.mouse_move(1, -1)
    state = mapper.snapshot(8)
    assert state.right_x == 0.0 and state.right_y == 0.0


def test_idle_decay_applies_even_after_previous_movement() -> None:
    mapper = InputMapper(normalize_config({"mouse_sensitivity": 0.01, "mouse_decay_ms": 100}))
    mapper.mouse_move(50, 0)
    assert mapper.snapshot(10).right_x == pytest.approx(0.5)
    first = mapper.snapshot(100).right_x
    second = mapper.snapshot(100).right_x
    third = mapper.snapshot(100).right_x
    assert first == pytest.approx(0.5 * math.exp(-1.0))
    assert second == pytest.approx(0.5 * math.exp(-2.0))
    assert third == 0.0  # below output deadzone
    assert mapper._right_x == pytest.approx(0.5 * math.exp(-3.0))

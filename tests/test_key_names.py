from __future__ import annotations

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows pynput backend")

pytest.importorskip("pynput")

from pynput import keyboard  # noqa: E402

from keypad.app import key_name  # noqa: E402


def kc(vk: int, char: str | None = None) -> keyboard.KeyCode:
    return keyboard.KeyCode(vk=vk, char=char)


def test_letters_use_physical_position_not_layout_char() -> None:
    # Russian layout produces 'ц' for VK_W, 'ф' for VK_A, etc.
    assert key_name(kc(0x57, "ц")) == "w"
    assert key_name(kc(0x41, "ф")) == "a"
    assert key_name(kc(0x53, "ы")) == "s"
    assert key_name(kc(0x44, "в")) == "d"
    assert key_name(kc(0x45, "у")) == "e"


def test_digits_numpad_and_oem_keys() -> None:
    assert key_name(kc(0x31, "1")) == "1"
    assert key_name(kc(0x60)) == "num0"
    assert key_name(kc(0x69)) == "num9"
    assert key_name(kc(0xBD, "-")) == "-"
    assert key_name(kc(0xBF, ".")) == "/"


def test_special_keys() -> None:
    assert key_name(keyboard.Key.space) == "space"
    assert key_name(keyboard.Key.f8) == "f8"
    assert key_name(keyboard.Key.up) == "up"


def test_fallback_to_char_without_vk() -> None:
    assert key_name(keyboard.KeyCode(char="W")) == "W"
    assert key_name(keyboard.KeyCode(char=None)) is None
    assert key_name("not-a-key") is None

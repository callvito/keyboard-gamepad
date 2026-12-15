from __future__ import annotations

import argparse
import sys
from pathlib import Path

from keypad.app import GamepadApp
from keypad.config import ConfigError, load_config


def base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError):
            pass

    parser = argparse.ArgumentParser(description="Эмулятор геймпада Xbox 360 с клавиатуры и мыши.")
    parser.add_argument("config", nargs="?", help="путь к config.json (по умолчанию рядом с программой)")
    args = parser.parse_args(argv)

    config_path = Path(args.config).resolve() if args.config else base_dir() / "config.json"
    try:
        config = load_config(config_path)
    except (ConfigError, OSError) as exc:
        print(f"Ошибка конфигурации: {exc}", flush=True)
        return 2
    return GamepadApp(config).run()


if __name__ == "__main__":
    raise SystemExit(main())

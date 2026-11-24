"""Settings persisted to %APPDATA%/VaarthAI/settings.json (same file as v1)."""

import json
import os
from dataclasses import dataclass, asdict, field
from pathlib import Path

DEFAULTS = {
    "hotkey": "ControlRight",
    "auto_pause_fullscreen": True,
    "model": "large-v3",
    "tap_threshold_ms": 300,
    "double_tap_ms": 400,
    # opt-in: saving recordings + transcripts to data/ for fine-tuning is
    # never on silently (settings panel: "Save recordings for training")
    "logging_enabled": False,
}


@dataclass
class Settings:
    hotkey: str = DEFAULTS["hotkey"]
    auto_pause_fullscreen: bool = DEFAULTS["auto_pause_fullscreen"]
    model: str = DEFAULTS["model"]
    tap_threshold_ms: int = DEFAULTS["tap_threshold_ms"]
    double_tap_ms: int = DEFAULTS["double_tap_ms"]
    logging_enabled: bool = DEFAULTS["logging_enabled"]

    @staticmethod
    def path() -> Path:
        base = Path(os.environ.get("APPDATA", ".")) / "VaarthAI"
        base.mkdir(parents=True, exist_ok=True)
        return base / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8"))
            # drop hand-edited values of the wrong type (a string double_tap_ms
            # would crash QTimer later) instead of discarding the whole file
            return cls(**{
                k: data[k] for k in DEFAULTS
                if k in data and type(data[k]) is type(DEFAULTS[k])
            })
        except Exception:
            return cls()

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

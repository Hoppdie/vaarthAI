"""Settings persisted to %APPDATA%/VaarthAI/settings.json (same file as v1)."""

import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path

# prompt mode turns on by itself in these: program file names, and words in a window's title
PROMPT_APPS = ("code.exe, cursor.exe, windsurf.exe, zed.exe, kiro.exe, trae.exe, claude.exe, chatgpt.exe, "
               "ChatGPT, Claude, Lovable, bolt.new, Replit, Gemini")

DEFAULTS = {
    "hotkey": "ControlRight",
    "auto_pause_fullscreen": True,
    "model": "large-v3",
    "tap_threshold_ms": 300,
    "double_tap_ms": 400,
    # opt-in: saving recordings + transcripts to data/ for fine-tuning is
    # never on silently (settings panel: "Save recordings for training")
    "logging_enabled": False,
    # pill's top-left on screen after the user drags it; -1 = bottom centre
    "pill_x": -1,
    "pill_y": -1,
    "microphone": "",        # input device name; "" = whatever Windows uses
    "welcomed": False,       # the full window has opened by itself once
    "setup_done": False,     # the full window's Get started list was dismissed
    "show_in_recordings": False,  # pill visible in screenshots, without the frosted glass
    "window_place": "",      # full window's saveGeometry(), base64
    # prompt mode: what you say becomes a prompt for an AI coding tool
    "prompt_always": False,  # the switch on the pill
    "prompt_in_apps": True,  # by itself in PROMPT_APPS, once a writer is set up
    "prompt_apps": PROMPT_APPS,
    "prompt_writer": "local",  # local | claude | other; keys are in Windows Credential Manager
    "prompt_other_url": "",  # an OpenAI-compatible address, e.g. https://api.openai.com/v1
    "prompt_other_model": "",
}


# numbers outside these would crash Qt (or make the shortcut unusable)
RANGES = {"tap_threshold_ms": (0, 2000), "double_tap_ms": (0, 2000),
          "pill_x": (-100_000, 100_000), "pill_y": (-100_000, 100_000)}


CHOICES = {"prompt_writer": ("local", "claude", "other")}


def _usable(key: str, value) -> bool:
    low, high = RANGES.get(key, (0, 0))
    return (type(value) is type(DEFAULTS[key]) and (key not in RANGES or low <= value <= high)
            and (key not in CHOICES or value in CHOICES[key]))


def data_dir() -> Path:
    """Where opted-in recordings go: this Windows user's private folder, not the
    repo (which other accounts can read, and OneDrive may sync). A clone that
    already holds recordings from earlier versions keeps using them."""
    legacy = Path(__file__).resolve().parent.parent.parent / "data"
    if (legacy / "vaarthai.db").exists():
        return legacy
    return Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or ".") / "VaarthAI" / "data"


def write_atomic(path: Path, text: str) -> None:
    """Write via a temp file + rename, so a crash mid-save can't leave a
    truncated file behind (which would silently reset settings/glossary)."""
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:  # an editor, antivirus or sync tool has it open for a moment
            if attempt == 4:
                raise
            time.sleep(0.05)


@dataclass
class Settings:
    hotkey: str = DEFAULTS["hotkey"]
    auto_pause_fullscreen: bool = DEFAULTS["auto_pause_fullscreen"]
    model: str = DEFAULTS["model"]
    tap_threshold_ms: int = DEFAULTS["tap_threshold_ms"]
    double_tap_ms: int = DEFAULTS["double_tap_ms"]
    logging_enabled: bool = DEFAULTS["logging_enabled"]
    pill_x: int = DEFAULTS["pill_x"]
    pill_y: int = DEFAULTS["pill_y"]
    microphone: str = DEFAULTS["microphone"]
    welcomed: bool = DEFAULTS["welcomed"]
    setup_done: bool = DEFAULTS["setup_done"]
    show_in_recordings: bool = DEFAULTS["show_in_recordings"]
    window_place: str = DEFAULTS["window_place"]
    prompt_always: bool = DEFAULTS["prompt_always"]
    prompt_in_apps: bool = DEFAULTS["prompt_in_apps"]
    prompt_apps: str = DEFAULTS["prompt_apps"]
    prompt_writer: str = DEFAULTS["prompt_writer"]
    prompt_other_url: str = DEFAULTS["prompt_other_url"]
    prompt_other_model: str = DEFAULTS["prompt_other_model"]

    @staticmethod
    def path() -> Path:
        base = Path(os.environ.get("APPDATA", ".")) / "VaarthAI"
        base.mkdir(parents=True, exist_ok=True)
        return base / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        try:
            data = json.loads(cls.path().read_text(encoding="utf-8-sig"))
            # drop unusable hand-edited values (a string double_tap_ms would
            # crash QTimer later) instead of discarding the whole file
            return cls(**{
                k: data[k] for k in DEFAULTS
                if k in data and _usable(k, data[k])
            })
        except Exception:
            return cls()

    def save(self) -> None:
        write_atomic(self.path(), json.dumps(asdict(self), indent=2))

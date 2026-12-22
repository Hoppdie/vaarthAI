"""A small error log, so a problem leaves a trace: %LOCALAPPDATA%\\VaarthAI\\errors.log.

It holds the kind of error and where in the code it happened, never the message:
messages can quote dictated words, file names or the Windows user name.
"""

import os
import sys
import threading
import time
import traceback
from pathlib import Path

MAX_BYTES = 100_000


def path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or ".") / "VaarthAI" / "errors.log"


def write(stage: str, exc: BaseException) -> None:
    try:
        frames = traceback.extract_tb(exc.__traceback__)[-6:]
        where = " < ".join(f"{Path(f.filename).name}:{f.lineno}" for f in reversed(frames))
        code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
        code = f" {code}" if isinstance(code, int) else ""
        p = path()
        p.parent.mkdir(parents=True, exist_ok=True)
        old = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {stage}: {type(exc).__name__}{code} at {where or '?'}\n"
        p.write_text((old + line)[-MAX_BYTES:], encoding="utf-8")
    except Exception:
        pass  # logging must never be what breaks the app


def install() -> None:
    """Catch what nothing else caught. Under pythonw there is no console at all,
    and libraries that print to it would fail, so give them somewhere to write."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    shown = sys.excepthook

    def hook(kind, exc, tb):
        write("unexpected", exc)
        shown(kind, exc, tb)

    sys.excepthook = hook
    threading.excepthook = lambda args: args.exc_value and hook(args.exc_type, args.exc_value, args.exc_traceback)

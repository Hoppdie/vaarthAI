"""User-editable slang glossary applied to transcripts before typing.

Whisper leaves Tanglish slang it can't translate romanized in the English
output ("pakka", "semma"...). Until the personal LoRA fine-tune (Phase 4)
learns them, this maps known words. Edit %APPDATA%/VaarthAI/glossary.json —
changes are picked up on the next utterance, no restart needed.
"""

import json
import os
import re
from pathlib import Path

DEFAULTS = {
    "pakka": "perfect",
    "semma": "awesome",
    "vera level": "next level",
    "scene illa": "not happening",
    "sema": "awesome",
}


def _path() -> Path:
    base = Path(os.environ.get("APPDATA", ".")) / "VaarthAI"
    base.mkdir(parents=True, exist_ok=True)
    return base / "glossary.json"


class Glossary:
    def __init__(self):
        self._mtime = 0.0
        self._pattern: re.Pattern | None = None
        self._mapping: dict[str, str] = {}
        try:
            p = _path()
            if not p.exists():
                p.write_text(json.dumps(DEFAULTS, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # unwritable APPDATA: run without a glossary rather than crash

    def _reload_if_changed(self) -> None:
        p = _path()
        try:
            mtime = p.stat().st_mtime
            if mtime == self._mtime:
                return
            raw = json.loads(p.read_text(encoding="utf-8"))
            self._mapping = {str(k).lower(): str(v) for k, v in raw.items() if str(k).strip()}
            self._mtime = mtime
            if self._mapping:
                # longest keys first so "vera level" wins over "vera"
                keys = sorted(self._mapping, key=len, reverse=True)
                self._pattern = re.compile(
                    r"\b(" + "|".join(re.escape(k) for k in keys) + r")\b", re.IGNORECASE
                )
            else:
                self._pattern = None
        except Exception:
            pass  # malformed json: keep last good mapping

    def add(self, heard: str, meaning: str) -> None:
        """Persist a new mapping to glossary.json (picked up next utterance)."""
        p = _path()
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            raw = {}
        if not isinstance(raw, dict):
            raw = {}
        raw[heard.strip().lower()] = meaning.strip()
        p.write_text(json.dumps(raw, indent=2, ensure_ascii=False), encoding="utf-8")
        self._mtime = 0.0  # force reload on next apply()

    def apply(self, text: str) -> str:
        self._reload_if_changed()
        if not text or not self._pattern:
            return text
        def sub(m: re.Match) -> str:
            # .get: IGNORECASE matching can disagree with .lower() on some
            # Unicode (e.g. "İ"), which would KeyError mid-utterance
            repl = self._mapping.get(m.group(0).lower(), m.group(0))
            # preserve leading capitalization ("Pakka" -> "Perfect") without
            # lowercasing the rest ("GitHub" must stay "GitHub")
            return repl[:1].upper() + repl[1:] if m.group(0)[0].isupper() else repl
        return self._pattern.sub(sub, text)

"""Slang glossary applied to transcripts before typing.

Whisper leaves Tanglish slang it can't translate romanized in the English
output ("machan", "semma"...). Until the personal LoRA fine-tune (Phase 4)
learns them, this maps known words to their meaning.

Two layers, user wins:
  BUILTIN  — common Tanglish slang shipped with the app (below)
  glossary.json in %APPDATA%/VaarthAI — your own words; taught from the pill
             via the pen button, or edited by hand. Map a built-in word to ""
             to switch it off. Keys starting with "_" are comments.
Changes are picked up on the next utterance, no restart needed.
"""

import difflib
import json
import os
import re
from pathlib import Path

from .settings import write_atomic

# Romanized spellings Whisper actually emits, incl. common variants. Only words
# that never occur in normal English output — "mass", "scene", "sari" etc. are
# left out because rewriting them would corrupt real English.
BUILTIN = {
    # address / people
    "machan": "dude", "machi": "dude", "macha": "dude", "machaan": "dude",
    "dei": "hey", "dai": "hey",
    "thala": "boss", "thalaiva": "boss", "thalaivar": "boss",
    "loosu": "crazy",
    # praise
    "semma": "awesome", "sema": "awesome",
    "vera level": "next level",
    "kalakkal": "awesome", "kalakkita": "you nailed it", "kalakkitta": "you nailed it",
    "kalakura": "rocking it", "kalakkura": "rocking it",
    "gethu": "cool",
    "pakka": "perfect",
    "bayangaram": "extremely", "bayangara": "extremely",
    # put-downs / moods
    "mokka": "lame", "mokkai": "lame",
    "sappa": "lousy",
    "vetti": "idle",
    "polambal": "whining",
    "kaduppu": "annoyed", "kadupu": "annoyed",
    "jollu": "drooling",
    "kalaai": "teasing", "kalaikadha": "don't tease me", "kalaikathe": "don't tease me",
    "mattikitta": "got caught", "maatikitta": "got caught",
    # phrases
    "scene illa": "not happening",
    "scene podadhe": "stop showing off", "scene podathe": "stop showing off",
    # fillers
    "summa": "just", "chumma": "just",
    "seri": "okay", "aama": "yes",
}

_HELP = {
    "_help": "Your slang: \"word Whisper typed\": \"what it means\". "
             "Overrides the built-in list; map a built-in word to \"\" to disable it."
}

_PUNCT = ".,!?;:\"'"


def _path() -> Path:
    base = Path(os.environ.get("APPDATA", ".")) / "VaarthAI"
    base.mkdir(parents=True, exist_ok=True)
    return base / "glossary.json"


def slang_pair(before: str, after: str, max_words: int = 3) -> tuple[str, str] | None:
    """The one word/phrase the user replaced when correcting a sentence.

    Only a single short replacement counts ("semma scene" -> "awesome scene"
    yields ("semma", "awesome")). Rewording, insertions, several edits, or
    long spans return None: those are sentence fixes for training data, and
    learning them as glossary rules would rewrite normal English everywhere.
    """
    a, b = before.split(), after.split()
    norm = lambda ws: [w.strip(_PUNCT).lower() for w in ws]
    ops = [op for op in difflib.SequenceMatcher(a=norm(a), b=norm(b), autojunk=False).get_opcodes()
           if op[0] != "equal"]
    if len(ops) != 1 or ops[0][0] != "replace":
        return None
    _, i1, i2, j1, j2 = ops[0]
    if i2 - i1 > max_words or j2 - j1 > max_words:
        return None
    old = " ".join(a[i1:i2]).strip(_PUNCT)
    new = " ".join(b[j1:j2]).strip(_PUNCT)
    return (old, new) if old and new and old.lower() != new.lower() else None


class Glossary:
    def __init__(self):
        self._mtime: float | None = None
        self._pattern: re.Pattern | None = None
        self._mapping: dict[str, str] = {}
        try:
            p = _path()
            if not p.exists():
                p.write_text(json.dumps(_HELP, indent=2, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass  # unwritable APPDATA: built-ins only, rather than crash

    def _load_user(self, strict: bool = False) -> dict:
        """User glossary.json; with strict, a malformed file raises instead of
        reading as empty (so a typo doesn't silently drop every user word)."""
        try:
            raw = json.loads(_path().read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except Exception:
            if strict:
                raise
            return {}
        if not isinstance(raw, dict):
            if strict:
                raise ValueError("glossary.json must be a JSON object")
            return {}
        return raw

    def _reload_if_changed(self) -> None:
        try:
            mtime = _path().stat().st_mtime
        except OSError:
            mtime = 0.0  # no file: built-ins only
        if mtime == self._mtime:
            return
        try:
            user = {
                str(k).strip().lower(): str(v).strip()
                for k, v in self._load_user(strict=True).items()
                if str(k).strip() and not str(k).startswith("_")
            }
        except Exception:
            return  # malformed json: keep last good mapping, retry on next save
        mapping = {**BUILTIN, **user}
        self._mapping = {k: v for k, v in mapping.items() if v}  # "" disables
        self._mtime = mtime
        if self._mapping:
            # longest keys first so "vera level" wins over "vera"
            keys = sorted(self._mapping, key=len, reverse=True)
            self._pattern = re.compile(
                r"\b(" + "|".join(re.escape(k) for k in keys) + r")\b", re.IGNORECASE
            )
        else:
            self._pattern = None

    def add(self, heard: str, meaning: str) -> None:
        """Persist a mapping to glossary.json (picked up next utterance).
        Raises ValueError rather than overwrite a hand-edited file that has a typo."""
        raw = self._load_user(strict=True)
        raw[heard.strip().strip(_PUNCT).lower()] = meaning.strip()
        write_atomic(_path(), json.dumps(raw, indent=2, ensure_ascii=False))
        self._mtime = None  # force reload on next apply()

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

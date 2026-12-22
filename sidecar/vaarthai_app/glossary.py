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
# that never occur in normal English output. Left out on purpose: mass, scene,
# sari; dei/dai (DEI, the DAI token), seri (a Malaysian title), summa/chumma
# (summa cum laude, and many senses), thala/thalaiva/thalaivar (what people call
# Dhoni, Ajith, Rajinikanth), vetti (also a dhoti).
BUILTIN = {
    # address / people
    "machan": "dude", "machi": "dude", "macha": "dude", "machaan": "dude",
    "loosu": "crazy",
    # praise
    "semma": "awesome", "sema": "awesome",
    "vera level": "next level",
    "kalakkal": "awesome", "kalakkita": "you nailed it", "kalakkitta": "you nailed it",
    "kalakura": "rocking it", "kalakkura": "rocking it",
    "gethu": "cool",
    "pakka": "perfect",
    "bayangaram": "crazy", "bayangara": "crazy",
    # put-downs / moods
    "mokka": "lame", "mokkai": "lame",
    "sappa": "lame",
    "polambal": "whining",
    "kaduppu": "annoyed", "kadupu": "annoyed",
    "jollu": "drooling",
    "kalaai": "tease", "kalaikadha": "don't tease me", "kalaikathe": "don't tease me",
    "mattikitta": "got caught", "maatikitta": "got caught",
    # phrases
    "scene illa": "not happening",
    "scene podadhe": "stop showing off", "scene podathe": "stop showing off",
    # fillers
    "aama": "yes",
}
# Built-ins used to address someone: fine with a capital mid-sentence ("Hey
# Machan"). Any other capitalised built-in there is a name ("Vauxhall Mokka").
_ADDRESS = {"machan", "machi", "macha", "machaan"}

_HELP = {
    "_help": "Your slang: \"word Whisper typed\": \"what it means\". "
             "Overrides the built-in list; map a built-in word to \"\" to disable it."
}

_PUNCT = ".,!?;:\"'“”‘’"

# A word counts only when it stands alone: not inside an email address, link,
# file name or hyphenated word. \b would also treat Tamil vowel signs as word
# ends, so the whole Tamil block is counted as letters.
_LETTER = r"\w\u0B80-\u0BFF"
_START = rf"(?<![{_LETTER}@/\\-])(?<![{_LETTER}]\.)"
_END = rf"(?![{_LETTER}@/\\-])(?!\.[{_LETTER}])"
_ARTICLE = rf"(?:(?<![{_LETTER}])(?P<article>an?)(?P<gap>\s+))?"


def key_of(word: str) -> str:
    """How a word is stored: lower case, single spaces, no punctuation around it."""
    return " ".join(word.strip().strip(_PUNCT).lower().split()).lstrip("_")


def path() -> Path:
    return _path()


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


def _meaning(value) -> str | None:
    """A meaning as written in the file; null means "", None = not usable."""
    if value is None:
        return ""
    return str(value).strip() if type(value) in (str, int, float) else None


class Glossary:
    def __init__(self):
        self._mtime: float | None = None
        self._pattern: re.Pattern | None = None
        self._mapping: dict[str, str] = {}
        self.problem = ""  # what is wrong with glossary.json, "" if nothing
        self._user: set[str] = set()  # keys the user chose, applied whatever the capitals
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
            raw = json.loads(_path().read_text(encoding="utf-8-sig"))  # some editors add a BOM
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
        self._mtime, self.problem = mtime, ""
        try:
            user = {
                k.strip().lower(): _meaning(v)
                for k, v in self._load_user(strict=True).items()
                if k.strip() and not k.startswith("_") and _meaning(v) is not None
            }
        except Exception as e:
            self.problem = str(e) if isinstance(e, ValueError) else ""
            if isinstance(e, OSError):
                self._mtime = None  # another program has it open: read it next time
            if self._mapping:
                return  # malformed json: keep last good mapping, retry on next save
            user = {}  # nothing loaded yet: the built-in words still work
        mapping = {**BUILTIN, **user}
        self._mapping = {k: v for k, v in mapping.items() if v}  # "" disables
        self._user = set(user)
        if self._mapping:
            # longest keys first so "vera level" wins over "vera"
            keys = sorted(self._mapping, key=len, reverse=True)
            self._pattern = re.compile(
                _ARTICLE + _START + "(?P<word>" + "|".join(re.escape(k) for k in keys) + ")" + _END,
                re.IGNORECASE,
            )
        else:
            self._pattern = None

    def check(self) -> str:
        """Read the file now if it changed; returns what is wrong with it, or ""."""
        self._reload_if_changed()
        return self.problem

    def user_words(self) -> dict[str, str]:
        """The user's entries as stored ("" = built-in switched off).
        Raises ValueError if the file has a typo."""
        return {key_of(k): _meaning(v) for k, v in self._load_user(strict=True).items()
                if key_of(k) and not k.startswith("_") and _meaning(v) is not None}

    def _without(self, *words: str) -> dict:
        gone = {key_of(w) for w in words}
        return {k: v for k, v in self._load_user(strict=True).items()
                if k.startswith("_") or key_of(k) not in gone}

    def _store(self, raw: dict) -> None:
        write_atomic(_path(), json.dumps(raw, indent=2, ensure_ascii=False))
        self._mtime = None  # force reload on next apply()

    def add(self, heard: str, meaning: str, replaces: str = "") -> None:
        """Persist a mapping to glossary.json (picked up next utterance).
        Raises ValueError rather than overwrite a hand-edited file that has a typo."""
        self._store({**self._without(heard, replaces), key_of(heard): meaning.strip()})

    def remove(self, heard: str) -> None:
        """Forget the user's entry; a built-in of the same name applies again."""
        self._store(self._without(heard))

    def _is_name(self, word: str, before: str) -> bool:
        """Capitals mean a name or abbreviation, unless they just start a sentence."""
        if word.lower() in self._user or not word[0].isupper():
            return False
        if len(word) > 1 and word.isupper():
            return True
        starts_sentence = not before.strip() or before.rstrip()[-1] in ".!?:\"“‘"
        return not starts_sentence and word.lower() not in _ADDRESS

    def apply(self, text: str) -> str:
        self._reload_if_changed()
        if not text or not self._pattern:
            return text

        def sub(m: re.Match) -> str:
            word, article = m["word"], m["article"]
            if self._is_name(word, text[: m.start("word")]):
                return m[0]
            # .get: IGNORECASE matching can disagree with .lower() on some
            # Unicode (e.g. "İ"), which would KeyError mid-utterance
            repl = self._mapping.get(word.lower(), word)
            # preserve leading capitalization ("Pakka" -> "Perfect") without
            # lowercasing the rest ("GitHub" must stay "GitHub")
            if word[0].isupper():
                repl = repl[:1].upper() + repl[1:]
            if not article:
                return repl
            right = article[0] + ("n" if repl[:1].lower() in "aeiou" else "")  # "an awesome"
            return right + m["gap"] + repl

        return self._pattern.sub(sub, text)

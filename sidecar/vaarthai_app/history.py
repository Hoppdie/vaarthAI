"""Dictations of the current session, held in memory only.

Saving to disk is opt-in (datastore.py). This list is not a way around that: it
never touches a file, holds text but no audio, and is gone when the app quits.
"""

import time
from dataclasses import dataclass, field, replace

LIMIT = 200  # oldest entries drop off first
# The engine reports this or less when it had to rescue a repetition loop. Higher
# scores say nothing useful: ordinary good clips measured 0.33 to 0.68.
DOUBTFUL = 0.3


def is_doubtful(confidence: float | None) -> bool:
    """Should the user be asked to check this text? Below 0 means unknown."""
    return confidence is not None and 0 <= confidence <= DOUBTFUL


@dataclass(frozen=True)
class Entry:
    id: str
    text: str                         # what was typed, or the user's corrected sentence
    when: float = field(default_factory=time.time)
    confidence: float | None = None   # 0..1, None if unknown
    saved: bool = False               # audio and text are also in the data folder
    fixed: bool = False               # the user corrected this one
    spoken: str = ""                  # prompt mode: what was said; text is the prompt


class SessionHistory:
    def __init__(self, limit: int = LIMIT):
        self._entries: list[Entry] = []  # newest first
        self._limit = limit

    def add(self, entry: Entry) -> None:
        self._entries.insert(0, entry)
        del self._entries[self._limit:]

    def get(self, entry_id: str) -> Entry | None:
        return next((e for e in self._entries if e.id == entry_id), None)

    def fix(self, entry_id: str, text: str) -> None:
        self._entries = [replace(e, text=text, fixed=True) if e.id == entry_id else e for e in self._entries]

    def remove(self, ids) -> None:
        gone = set(ids)
        self._entries = [e for e in self._entries if e.id not in gone]

    def forget_saved(self) -> None:
        """The saved copies were deleted, and these entries with them."""
        self._entries = [e for e in self._entries if not e.saved]

    def clear(self) -> None:
        self._entries = []

    def entries(self) -> list[Entry]:
        return list(self._entries)

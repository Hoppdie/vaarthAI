"""What the controller remembers: this session's dictations, saved recordings, and
the corrections people make. A mixin only to keep controller.py readable.

Two separate things: the session list lives in memory and is gone on quit; the
data store on disk exists only if the user switched saving on.
"""

import re
import sqlite3
import sys
from contextlib import contextmanager

from PySide6.QtCore import QTimer

from .english import is_everyday
from .glossary import slang_pair
from .history import Entry
from .settings import data_dir

SAVE_RETRY_MS = 3000


class Library:
    # expects from Controller: cfg, store, glossary, session, last_entry and the
    # signals error, taught, history_changed, logging_changed

    # ---------- saving recordings (opt-in) ----------

    def _open_store(self) -> None:
        from vaarthai_sidecar.datastore import DataStore

        self.store = DataStore(data_dir())

    def save_settings(self) -> bool:
        try:
            self.cfg.save()
            return True
        except OSError as e:
            self.error.emit(f"couldn't save settings: {e}")
            QTimer.singleShot(SAVE_RETRY_MS, self.save_settings_quietly)
            return False

    def save_settings_quietly(self) -> None:
        """Keep trying: a "stop saving recordings" that never reached the disk
        would be undone by the next start."""
        try:
            self.cfg.save()
        except OSError:
            QTimer.singleShot(SAVE_RETRY_MS, self.save_settings_quietly)

    def set_logging(self, enabled: bool) -> None:
        """Settings switch: start/stop saving recordings, live. Affects what is
        said from now on: an utterance keeps the consent it was recorded under."""
        if enabled and self.store is None:
            try:
                self._open_store()
            except Exception as e:
                enabled = False  # never claim to save when nothing is saved
                self.error.emit(f"couldn't open data store: {e}")
        elif not enabled and self.store is not None:
            # first, before anything that can fail: withdrawing consent must work
            store, self.store = self.store, None
            store.close()
        self.cfg.logging_enabled = enabled
        self.save_settings()
        self.logging_changed.emit(enabled)
        self.history_changed.emit()

    @contextmanager
    def _saved(self):
        """The data store if one exists on disk, else None. Looking never creates one."""
        if self.store is not None:
            yield self.store
        elif not (data_dir() / "vaarthai.db").exists():
            yield None
        else:
            from vaarthai_sidecar.datastore import DataStore

            store = DataStore(data_dir())
            try:
                yield store
            finally:
                store.close()

    # ---------- history ----------

    def saved_history(self, query: str = "", limit: int = 300) -> tuple[list[Entry], int, int]:
        """(newest matches, number of matches, number saved). Rows hold the raw model
        output, so the glossary is applied to show what was typed."""
        try:
            with self._saved() as store:
                rows = store.rows() if store else []
        except (OSError, sqlite3.Error) as e:
            self.error.emit(f"couldn't read saved recordings: {e}")
            rows = []
        query, found, matches = query.casefold(), [], 0
        if not query:  # nothing to search: only what is shown needs the glossary
            matches, rows_shown = len(rows), rows[:limit]
        for uid, when, raw, corrected, confidence in rows if query else rows_shown:
            text = corrected or self.glossary.apply(raw)
            if query in text.casefold():
                matches += bool(query)
                if len(found) < limit:
                    found.append(Entry(uid, text, when, confidence, True, corrected is not None))
        return found, matches, len(rows)

    def storage(self) -> tuple[int, float, int]:
        """(recordings, hours, bytes)"""
        try:
            with self._saved() as store:
                if store:
                    s = store.stats()
                    return s["utterances"], s["audio_hours"], store.size_bytes()
        except (OSError, sqlite3.Error):
            pass
        return 0, 0.0, 0

    def delete_history(self, ids: list[str]) -> None:
        self._delete(ids)
        self.session.remove(ids)
        if self.last_entry and self.last_entry.id in ids:
            self.last_entry = None
        self.history_changed.emit()

    def clear_history(self, scope: str) -> None:
        """scope "session": these dictations, saved or not. "saved": everything in the data folder."""
        if scope == "session":
            self.delete_history([e.id for e in self.session.entries()])
            return
        self._epoch += 1  # what is still being transcribed must not be saved afterwards
        self._delete(None)
        self.session.forget_saved()
        if self.last_entry and self.last_entry.saved:
            self.last_entry = None
        self.history_changed.emit()

    def _delete(self, ids: list[str] | None) -> None:
        try:
            with self._saved() as store:
                failed = store.delete(ids) if store else 0
        except (OSError, sqlite3.Error) as e:
            self.error.emit(f"couldn't delete saved recordings: {e}")
            return
        if failed:
            self.error.emit(f"couldn't delete {failed} files: another program has them open")

    # ---------- corrections ----------

    def flag_last(self) -> bool:
        """Mark the last result as wrong. Only means something for saved recordings."""
        entry = self.last_entry
        if entry:
            try:
                with self._saved() as store:
                    if store and store.flag(entry.id):
                        self.taught.emit("Marked as wrong")
                        return True
            except (OSError, sqlite3.Error) as e:
                print(f"[vaarthai] flag failed: {e}", file=sys.stderr)
        self.taught.emit("Recordings are off, so there is nothing to mark")
        return False

    @staticmethod
    def rule_from(heard: str, corrected: str) -> tuple[str, str] | None:
        """The word rule a correction would teach, or None. Everyday English is never
        a rule: "him" corrected to "her" fixes that sentence, not every later one."""
        pair = slang_pair(heard, corrected)
        return None if pair is None or is_everyday(pair[0]) else pair

    def teach(self, heard: str, corrected: str, utterance_id: str | None = None,
              learn: bool = True) -> None:
        """The user fixed a result: learn the slang word, correct the sentence.

        heard is that result's full text, or just the wrong word of the last one.
        utterance_id says which result was on screen; dictating again while the
        dialog is open must not move the correction to the newer one.
        learn=False corrects the sentence without adding a word rule.
        """
        entry = self.session.get(utterance_id) if utterance_id else self.last_entry
        utterance_id = utterance_id or (entry.id if entry else None)
        text = entry.text if entry else (heard if utterance_id else "")
        heard, corrected = heard.strip(), corrected.strip()
        if text and heard.lower() == text.strip().lower():
            sentence = corrected
        else:
            # just the wrong word: rebuild the sentence around it
            hit = re.compile(r"(?<!\w)" + re.escape(heard) + r"(?!\w)", re.IGNORECASE)
            sentence = hit.sub(lambda _: corrected, text) if hit.search(text) else None

        notes = []
        pair = self.rule_from(heard, corrected) if learn else None
        if pair:
            try:
                self.glossary.add(*pair)
                notes.append(f"Learned “{pair[0]}” → “{pair[1]}”")
            except (OSError, ValueError) as e:  # ValueError: glossary.json has a typo
                self.error.emit(f"couldn't save glossary: {e}")
        if sentence and utterance_id:
            self.session.fix(utterance_id, sentence)
            if self.last_entry and self.last_entry.id == utterance_id:
                self.last_entry = self.session.get(utterance_id) or self.last_entry
            saved = False
            try:
                with self._saved() as store:
                    saved = bool(store) and store.flag(utterance_id, sentence)
            except (OSError, sqlite3.Error) as e:
                print(f"[vaarthai] saving the correction failed: {e}", file=sys.stderr)
            notes.append("saved for training" if saved else "" if pair else "Correction saved")
            self.history_changed.emit()
        self.taught.emit(" · ".join(filter(None, notes)) or "Nothing changed")

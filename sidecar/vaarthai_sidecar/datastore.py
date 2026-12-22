"""Utterance logging: WAVs on disk, metadata in SQLite (docs/FINETUNING.md schema).

Opt-in, and everything stays on this PC. Closing the store (the user switched
saving off) is final: nothing that was still in flight is written afterwards.
"""

import json
import sqlite3
import threading
import time
import wave
from pathlib import Path

import numpy as np

SCHEMA = """
CREATE TABLE IF NOT EXISTS utterances (
    id TEXT PRIMARY KEY,
    timestamp REAL NOT NULL,
    audio_path TEXT NOT NULL,
    raw_transcript TEXT NOT NULL,
    corrected_transcript TEXT,
    edited INTEGER NOT NULL DEFAULT 0,
    flagged INTEGER NOT NULL DEFAULT 0,
    confidence REAL,
    language TEXT,
    language_probs TEXT,
    latency_ms INTEGER,
    duration_s REAL,
    model_version TEXT
);
CREATE INDEX IF NOT EXISTS idx_utt_time ON utterances(timestamp);
CREATE INDEX IF NOT EXISTS idx_utt_flagged ON utterances(flagged);
"""


class DataStore:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.audio_dir = self.data_dir / "audio"
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        # App calls come from several threads (engine-load, transcribe, Qt main);
        # serialize with a lock instead of per-thread connections.
        self.db = sqlite3.connect(self.data_dir / "vaarthai.db", check_same_thread=False, timeout=1)
        self._lock = threading.Lock()
        self._closed = False
        with self._lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    def log(
        self,
        utterance_id: str,
        audio: np.ndarray,
        sample_rate: int,
        text: str,
        confidence: float | None,
        language: str | None,
        language_probs: dict | None,
        latency_ms: int,
        duration_s: float,
        model_version: str,
    ) -> bool:
        """Save one utterance; False if saving was switched off meanwhile."""
        wav_path = self.audio_dir / f"{utterance_id}.wav"
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        with self._lock:
            if self._closed:
                return False
            try:
                with wave.open(str(wav_path), "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(sample_rate)
                    wf.writeframes(pcm.tobytes())
                self._insert(utterance_id, wav_path, text, confidence, language,
                             language_probs, latency_ms, duration_s, model_version)
            except Exception:
                wav_path.unlink(missing_ok=True)  # never leave audio without its row
                raise
        return True

    def _insert(self, utterance_id, wav_path, text, confidence, language, language_probs,
                latency_ms, duration_s, model_version) -> None:
        with self.db:  # commits, or rolls back if the insert fails
            self.db.execute(
                "INSERT INTO utterances (id, timestamp, audio_path, raw_transcript, confidence,"
                " language, language_probs, latency_ms, duration_s, model_version)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    utterance_id,
                    time.time(),
                    str(wav_path.relative_to(self.data_dir)),
                    text,
                    confidence,
                    language,
                    json.dumps(language_probs) if language_probs else None,
                    latency_ms,
                    round(duration_s, 2),
                    model_version,
                ),
            )

    def flag(self, utterance_id: str, corrected_text: str | None = None) -> bool:
        """False if that utterance was never saved."""
        with self._lock:
            if self._closed:
                return False
            cur = self.db.execute(
                "UPDATE utterances SET flagged=1, corrected_transcript=COALESCE(?, corrected_transcript),"
                " edited=CASE WHEN ? IS NULL THEN edited ELSE 1 END WHERE id=?",
                (corrected_text, corrected_text, utterance_id),
            )
            self.db.commit()
            return cur.rowcount > 0

    def rows(self) -> list[tuple]:
        """Newest first: (id, timestamp, raw text, corrected text or None, confidence)."""
        with self._lock:
            return self.db.execute(
                "SELECT id, timestamp, raw_transcript, corrected_transcript, confidence"
                " FROM utterances ORDER BY timestamp DESC"
            ).fetchall()

    def delete(self, ids: list[str] | None = None) -> int:
        """Erase recordings and their text; None means everything, including training
        lists exported from them. Returns how many recordings could not be deleted."""
        everything = ids is None
        with self._lock:
            if everything:
                ids = [r[0] for r in self.db.execute("SELECT id FROM utterances")]
            gone, failed = [], 0
            for utterance_id in ids:
                try:
                    (self.audio_dir / f"{utterance_id}.wav").unlink(missing_ok=True)
                    gone.append((utterance_id,))
                except OSError:  # open in another program: keep the row so it can be retried
                    failed += 1
            self.db.execute("PRAGMA secure_delete=ON")  # overwrite the text, don't just unlink it
            with self.db:
                self.db.executemany("DELETE FROM utterances WHERE id=?", gone)
            if everything:
                kept = {f"{r[0]}.wav" for r in self.db.execute("SELECT id FROM utterances")}
                strays = [f for f in self.audio_dir.glob("*.wav") if f.name not in kept]
                for f in [*strays, *self.data_dir.glob("manifest*.jsonl")]:
                    try:
                        f.unlink(missing_ok=True)
                    except OSError:
                        failed += 1
                self.db.execute("VACUUM")
            else:
                failed += self._forget_in_lists([utterance_id for (utterance_id,) in gone])
            return failed

    def _forget_in_lists(self, ids: list[str]) -> int:
        """Take deleted recordings out of exported training lists as well."""
        failed = 0
        for f in self.data_dir.glob("manifest*.jsonl"):
            try:
                lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
                kept = [line for line in lines if not any(i in line for i in ids)]
                if len(kept) < len(lines):
                    f.write_text("".join(kept), encoding="utf-8")
            except OSError:
                failed += 1
        return failed

    def size_bytes(self) -> int:
        return sum(f.stat().st_size for f in self.audio_dir.glob("*.wav"))

    def stats(self) -> dict:
        with self._lock:
            row = self.db.execute(
                "SELECT COUNT(*), COALESCE(SUM(duration_s),0), SUM(flagged), SUM(edited) FROM utterances"
            ).fetchone()
        return {
            "utterances": row[0],
            "audio_hours": round(row[1] / 3600, 2),
            "flagged": row[2] or 0,
            "corrected": row[3] or 0,
        }

    def close(self) -> None:
        # under the lock: closing SQLite while log() is writing crashes the process
        with self._lock:
            self._closed = True
            self.db.close()

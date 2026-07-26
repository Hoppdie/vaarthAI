"""Utterance logging: WAVs on disk, metadata in SQLite (docs/FINETUNING.md schema).

Everything stays local under <repo>/data/. Logging can be disabled via settings.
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
        self.db = sqlite3.connect(self.data_dir / "vaarthai.db", check_same_thread=False)
        self._lock = threading.Lock()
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
    ) -> None:
        wav_path = self.audio_dir / f"{utterance_id}.wav"
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm.tobytes())
        with self._lock:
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
            self.db.commit()

    def flag(self, utterance_id: str, corrected_text: str | None = None) -> bool:
        with self._lock:
            cur = self.db.execute(
                "UPDATE utterances SET flagged=1, corrected_transcript=COALESCE(?, corrected_transcript),"
                " edited=CASE WHEN ? IS NULL THEN edited ELSE 1 END WHERE id=?",
                (corrected_text, corrected_text, utterance_id),
            )
            self.db.commit()
            return cur.rowcount > 0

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
        self.db.close()

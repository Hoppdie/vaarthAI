"""Controller: owns engine/recorder/datastore, runs the dictation state machine.

Hook-thread events arrive via Qt signals (thread-safe); heavy work (model load,
transcription) runs on a worker thread so the UI never blocks.
"""

import re
import sys
import threading
import time
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from . import fullscreen, inject
from .glossary import Glossary, slang_pair
from .settings import Settings


class Controller(QObject):
    # UI-facing signals
    state_changed = Signal(str)            # loading|idle|recording|transcribing|done|error
    level = Signal(float)                  # 0..1 mic RMS while recording
    result = Signal(str, float)            # text, confidence (-1 if unknown)
    error = Signal(str)
    ready = Signal(str, str)               # model, device
    latched_changed = Signal(bool)
    paused_changed = Signal(bool)
    taught = Signal(str)                   # human-readable "learned" note

    # internal: marshal hook-thread callbacks onto the Qt main thread
    _hotkey_signal = Signal(bool)
    hotkey_captured = Signal(str)  # emitted (thread-safe) when rebind capture fires
    hotkey_failed = Signal(str)    # emitted (thread-safe) if the hotkey can't register

    def __init__(self, cfg: Settings):
        super().__init__()
        self.cfg = cfg
        self.engine = None
        self.recorder = None
        self.store = None
        self.paused = False
        self.fs_paused = False
        self.latched = False
        self.glossary = Glossary()
        # back-to-back utterances spawn overlapping transcribe threads; one
        # model must not run two generate() calls at once
        self._engine_lock = threading.Lock()
        self._last_press: float | None = None
        self._press_started: float | None = None
        self._last_utterance_id: str | None = None
        self._last_text = ""  # what was typed for that utterance
        self._level_timer = QTimer(self)
        self._level_timer.setInterval(100)
        self._level_timer.timeout.connect(self._pump_level)
        self._hotkey_signal.connect(self._on_hotkey_main)

        self._fs_timer = QTimer(self)
        self._fs_timer.setInterval(2000)
        self._fs_timer.timeout.connect(self._poll_fullscreen)
        self._fs_timer.start()

    # ---------- lifecycle ----------

    def start_engine(self) -> None:
        threading.Thread(target=self._load, daemon=True, name="engine-load").start()

    def _load(self) -> None:
        try:
            from vaarthai_sidecar.engine import Engine
            from vaarthai_sidecar.record import Recorder

            self.engine = Engine(model_size=self.cfg.model)
            self.recorder = Recorder()
            if self.cfg.logging_enabled:
                self._open_store()
            self.ready.emit(self.cfg.model, self.engine.device)
            self.state_changed.emit("idle")
        except Exception as e:
            self.error.emit(f"engine failed: {e.__class__.__name__}: {e}")
            self.state_changed.emit("error")

    def _open_store(self) -> None:
        from vaarthai_sidecar.datastore import DataStore

        self.store = DataStore(Path(__file__).resolve().parent.parent.parent / "data")

    def set_logging(self, enabled: bool) -> None:
        """Settings switch: start/stop saving recordings for training, live."""
        self.cfg.logging_enabled = enabled
        self.cfg.save()
        if enabled and self.store is None:
            try:
                self._open_store()
            except Exception as e:
                self.error.emit(f"couldn't open data store: {e}")
        elif not enabled and self.store is not None:
            store, self.store = self.store, None
            store.close()

    # ---------- hotkey state machine (hold=PTT, double-tap=toggle) ----------

    def on_hotkey(self, pressed: bool) -> None:
        """Called from the hook thread — bounce to the Qt main thread."""
        self._hotkey_signal.emit(pressed)

    def _on_hotkey_main(self, pressed: bool) -> None:
        if self.engine is None or self.paused or self.fs_paused:
            return
        now = time.monotonic()
        if pressed:
            is_double = (
                self._last_press is not None
                and (now - self._last_press) * 1000 < self.cfg.double_tap_ms
            )
            self._last_press = now
            self._press_started = now
            if self.latched:
                self._set_latched(False)
                self._stop_and_transcribe()
            elif is_double:
                self._set_latched(True)  # recording already running from first tap
            else:
                self._start_recording()
        else:
            if self.latched:
                return
            held_ms = (now - (self._press_started or now)) * 1000
            if held_ms >= self.cfg.tap_threshold_ms:
                self._stop_and_transcribe()
            else:
                # Lone short tap: cancel unless it becomes a double-tap.
                QTimer.singleShot(self.cfg.double_tap_ms, self._maybe_cancel_tap)

    def _maybe_cancel_tap(self) -> None:
        if self.latched:
            return
        recent_press = (
            self._press_started is not None
            and (time.monotonic() - self._press_started) * 1000 < self.cfg.double_tap_ms
        )
        if not recent_press:
            self._cancel_recording()

    def _set_latched(self, value: bool) -> None:
        self.latched = value
        self.latched_changed.emit(value)

    # ---------- recording ----------

    def _start_recording(self) -> None:
        if self.recorder is None:
            return
        try:
            self.recorder.start()
        except Exception as e:
            self.error.emit(f"mic error: {e}")
            self.state_changed.emit("error")
            return
        self._level_timer.start()
        self.state_changed.emit("recording")

    def _cancel_recording(self) -> None:
        self._level_timer.stop()
        if self.recorder and self.recorder._stream is not None:
            self.recorder.stop()
        self.state_changed.emit("idle")

    def _pump_level(self) -> None:
        if self.recorder and self.recorder._chunks:
            import numpy as np

            chunk = self.recorder._chunks[-1]
            rms = float(np.sqrt(np.mean(chunk**2)))
            self.level.emit(min(1.0, rms * 8))

    def _stop_and_transcribe(self) -> None:
        from vaarthai_sidecar.engine import SAMPLE_RATE

        self._level_timer.stop()
        if self.recorder is None or self.recorder._stream is None:
            return
        audio = self.recorder.stop()
        if len(audio) < SAMPLE_RATE // 4:
            self.state_changed.emit("idle")
            return
        self.state_changed.emit("transcribing")
        threading.Thread(
            target=self._transcribe, args=(audio,), daemon=True, name="transcribe"
        ).start()

    def _recording_active(self) -> bool:
        return self.recorder is not None and self.recorder._stream is not None

    def _transcribe(self, audio) -> None:
        from vaarthai_sidecar.engine import SAMPLE_RATE

        try:
            with self._engine_lock:
                r = self.engine.transcribe(audio)
        except Exception as e:
            self.error.emit(f"transcribe failed: {e}")
            if not self._recording_active():
                self.state_changed.emit("error")
            return
        try:
            final_text = self.glossary.apply(r.text) if r.text else r.text
        except Exception:
            final_text = r.text  # a bad glossary entry must not eat the utterance
        if r.text:
            self._last_utterance_id = str(uuid.uuid4())
            self._last_text = final_text
            if self.store:
                try:
                    # raw model output goes to the DB (training data must stay
                    # unpolluted by glossary rewrites)
                    self.store.log(
                        self._last_utterance_id, audio, SAMPLE_RATE, r.text,
                        r.confidence, r.language, r.language_probs,
                        r.latency_ms, r.duration_s, self.cfg.model,
                    )
                except Exception as e:
                    print(f"[vaarthai] datastore log failed: {e}", file=sys.stderr)
            try:
                inject.type_text(final_text + " ")
            except Exception as e:
                self.error.emit(f"typing failed: {e}")
        # the user may already be dictating the next utterance; don't clobber
        # its "recording" UI with this one's result
        if self._recording_active():
            return
        self.result.emit(final_text, r.confidence if r.confidence is not None else -1.0)
        self.state_changed.emit("done")

    # ---------- pause / flag ----------

    def set_paused(self, value: bool) -> None:
        self.paused = value
        if value:
            self._set_latched(False)
            self._cancel_recording()
        self.paused_changed.emit(self.effective_paused())

    def effective_paused(self) -> bool:
        return self.paused or self.fs_paused

    def _poll_fullscreen(self) -> None:
        if not self.cfg.auto_pause_fullscreen:
            if self.fs_paused:
                self.fs_paused = False
                self.paused_changed.emit(self.effective_paused())
            return
        fs = fullscreen.foreground_is_fullscreen()
        if fs != self.fs_paused:
            self.fs_paused = fs
            if fs:
                self._set_latched(False)
                self._cancel_recording()
            self.paused_changed.emit(self.effective_paused())

    def flag_last(self) -> None:
        if self.store and self._last_utterance_id:
            self.store.flag(self._last_utterance_id)

    def teach(self, heard: str, corrected: str) -> None:
        """User fixed the last result in the Teach dialog.

        Learns a slang pair into the glossary, and stores the corrected
        sentence against the utterance (weighted 2x in the fine-tune export).
        `heard` is either the full last sentence (edited in place) or just
        the wrong word/phrase typed on its own.
        """
        last = self._last_text
        if last and heard.strip().lower() == last.strip().lower():
            sentence = corrected
            pair = slang_pair(heard, corrected)
        else:
            pair = (heard, corrected) if len(heard.split()) <= 3 else None
            # rebuild the corrected sentence so short pairs also yield training data
            hit = re.compile(r"\b" + re.escape(heard) + r"\b", re.IGNORECASE)
            sentence = hit.sub(lambda _: corrected, last) if last and hit.search(last) else None

        notes = []
        if pair:
            try:
                self.glossary.add(*pair)
                notes.append(f"Learned “{pair[0]}” → “{pair[1]}”")
            except (OSError, ValueError) as e:  # ValueError: glossary.json has a typo
                self.error.emit(f"couldn't save glossary: {e}")
        if sentence and self.store and self._last_utterance_id:
            try:
                self.store.flag(self._last_utterance_id, sentence)
                notes.append("saved for training")
            except Exception as e:
                print(f"[vaarthai] datastore flag failed: {e}", file=sys.stderr)
        if notes:
            self.taught.emit(" · ".join(notes))

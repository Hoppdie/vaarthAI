"""Controller: owns engine/recorder/datastore, runs the dictation state machine.

Hook-thread events arrive via Qt signals (thread-safe); heavy work (model load,
transcription, typing) runs on worker threads so the UI never blocks. Every
decision about what the UI shows is made on the Qt thread, in _on_finished():
only there is "is a new recording running?" a question with one answer.
"""

import os
import threading
import time
import uuid
from dataclasses import dataclass, field

from PySide6.QtCore import QObject, QTimer, Signal

from . import fullscreen, inject, log
from .diagnostics import STAGES, ErrorInfo, error_info, private_words
from .glossary import Glossary
from .history import Entry, SessionHistory
from .library import Library
from .prompt_mode import PromptMode
from .settings import Settings

SAMPLE_RATE = 16_000
MIN_AUDIO_S = 0.25
MAX_RECORDING_S = 600    # a forgotten hands-free session ends here
MIC_SILENT_S = 2.0       # no audio at all for this long: the microphone is gone
KEY_UP_POLLS = 3         # x100ms with the key physically up: its release was lost
CHORD_S = 1.0            # another key this soon means a shortcut (Ctrl+C), not dictation
LATCH_HOLD_MS = 600      # second tap held this long is push-to-talk, not hands-free


@dataclass
class Utterance:
    """One dictation, with everything decided while the user was speaking."""
    audio: object
    store: object            # the data store if saving was on when they started
    target: int              # window they were in when they finished
    focus: int               # and the control in it
    epoch: int               # changes when the user deletes all saved recordings
    withhold: str = ""       # show the text but don't type it, for this inject.NotTyped reason
    prompt: bool = False     # make a prompt of it, decided for the window it goes to
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    # filled in by the worker
    text: str = ""
    confidence: float | None = None
    saved: bool = False
    problem: str = ""        # why it wasn't typed, "" if it was
    failed: str = ""         # transcription itself failed
    incomplete: bool = False  # part of the recording could not be transcribed
    unsaved: str = ""        # saving was on but failed
    spoken: str = ""         # prompt mode: what was said, when text is the prompt made of it
    unprompted: str = ""     # prompt mode was wanted, but this is why the words were typed as said


class Controller(QObject, Library):
    # UI-facing signals
    state_changed = Signal(str)            # loading|idle|recording|transcribing|done|error
    level = Signal(float)                  # 0..1 mic RMS while recording
    result = Signal(str, float)            # text, confidence (-1 if unknown)
    undelivered = Signal(object, str)      # Entry, reason: written, but not typed anywhere
    error = Signal(str)
    ready = Signal(str, str)               # model, device
    latched_changed = Signal(bool)
    paused_changed = Signal(bool)
    taught = Signal(str)                   # human-readable note
    dictated = Signal(object)              # history.Entry, once per utterance that produced text
    history_changed = Signal()             # session list or saved recordings changed
    logging_changed = Signal(bool)         # what saving really is after a switch, not what was asked
    prompt_here = Signal(bool)             # recording started; will it become a prompt?

    # internal: marshal other threads' callbacks onto the Qt main thread
    _hotkey_signal = Signal(bool, float)
    _chord_signal = Signal()
    _finished = Signal(object)
    _loaded = Signal()
    _writing = Signal()
    hotkey_captured = Signal(str)  # emitted (thread-safe) when rebind capture fires
    hotkey_refused = Signal(str)   # emitted (thread-safe) for a key that can't be the shortcut
    hotkey_failed = Signal(str)    # emitted (thread-safe) if the hotkey can't register

    def __init__(self, cfg: Settings):
        super().__init__()
        self.cfg = cfg
        self.engine = None
        self.recorder = None
        self.store = None
        self.engine_state = "loading"     # loading|ready|failed
        self._loader: threading.Thread | None = None
        self.last_error: ErrorInfo | None = None
        self._private = private_words(os.environ)
        self.paused = False
        self.fs_paused = False
        self._fs_override = False         # user resumed during a fullscreen app
        self._away = False                # PC locked
        self.latched = False
        self.glossary = Glossary()
        self._glossary_told = ""          # the glossary.json mistake already reported
        self.session = SessionHistory()
        self.prompts = PromptMode(cfg)
        self.last_entry: Entry | None = None
        self.hook = None                  # KeyboardHook, to check the physical key
        # Utterances finish in the order they were spoken: one lock covers
        # transcribing AND typing, so a second one can't land inside the first.
        self._engine_lock = threading.Lock()
        self._pending = 0                 # utterances being transcribed or typed
        self._epoch = 0                   # see Utterance.epoch
        self._recording_store = None      # consent as it was when recording started
        self._last_press: float | None = None
        self._press_started: float | None = None
        self._latched_now = False         # hands-free began with the press still held
        self._unlatch_on_release = False
        self._key_up_polls = 0
        self._recording_since = 0.0

        self._level_timer = QTimer(self)
        self._level_timer.setInterval(100)
        self._level_timer.timeout.connect(self._pump_level)
        self._tap_timer = QTimer(self)
        self._tap_timer.setSingleShot(True)
        self._tap_timer.timeout.connect(self._cancel_recording)
        self._fs_timer = QTimer(self)
        self._fs_timer.setInterval(2000)
        self._fs_timer.timeout.connect(self._poll_fullscreen)
        self._fs_timer.start()

        self._hotkey_signal.connect(self._on_hotkey_main)
        self._chord_signal.connect(self._on_chord_main)
        self._finished.connect(self._on_finished)
        self._loaded.connect(self._on_loaded)
        self._writing.connect(self._on_writing)

    def _note_error(self, stage: str, exc: BaseException) -> None:
        """Remember what went wrong for "Report a problem", scrubbed at once."""
        log.write(stage, exc)
        if stage not in STAGES:
            return
        self.last_error = error_info(stage, exc, self._private)

    # ---------- lifecycle ----------

    def start_engine(self) -> None:
        """Load the model; call again to retry after a failure."""
        if self.engine_state == "ready" or (self._loader and self._loader.is_alive()):
            return
        self.engine_state = "loading"
        self.state_changed.emit("loading")
        self._loader = threading.Thread(target=self._load, daemon=True, name="engine-load")
        self._loader.start()

    def _load(self) -> None:
        try:
            from vaarthai_sidecar.engine import Engine
            from vaarthai_sidecar.record import Recorder

            engine = Engine(model_size=self.cfg.model)
            self.recorder = Recorder()
            self.engine = engine
            self.engine_state = "ready"
            self.ready.emit(self.cfg.model, engine.device)
            self.state_changed.emit("idle")
            self._loaded.emit()
        except Exception as e:
            self.engine_state = "failed"
            self._note_error("engine", e)
            self.error.emit(f"engine failed: {e.__class__.__name__}: {e}")
            self.state_changed.emit("error")

    def _on_loaded(self) -> None:
        """Dictation works now; what is left can fail without stopping it."""
        if self.cfg.logging_enabled and self.store is None:
            try:
                self._open_store()
            except Exception as e:
                self._note_error("store", e)
                self.error.emit(f"couldn't open data store: {e}")
                self.logging_changed.emit(False)
        self._check_glossary()

    def _check_glossary(self) -> None:
        problem = self.glossary.check()
        if problem and problem != self._glossary_told:
            self.error.emit(f"word list problem: {problem}")
        self._glossary_told = problem

    # ---------- hotkey state machine (hold=PTT, double-tap=toggle) ----------

    def on_hotkey(self, pressed: bool) -> None:
        """Called from the hook thread — bounce to the Qt main thread. Stamped here:
        opening a slow (Bluetooth) mic can hold up the main thread for longer than
        a double-tap lasts."""
        self._hotkey_signal.emit(pressed, time.monotonic())

    def on_chord(self) -> None:
        """Hook thread: the hotkey turned out to be part of a shortcut (Ctrl+C)."""
        self._chord_signal.emit()

    def _on_hotkey_main(self, pressed: bool, now: float) -> None:
        if self.engine is None or self.effective_paused():
            return
        if pressed:
            self._tap_timer.stop()
            is_double = (
                self._last_press is not None
                and (now - self._last_press) * 1000 < self.cfg.double_tap_ms
                and self._recording_active()  # nothing to latch onto otherwise
            )
            self._last_press = self._press_started = now
            if self.latched:
                self._unlatch_on_release = True  # unless it becomes Ctrl+C
            elif is_double:
                self._set_latched(True)  # recording already running from first tap
                self._latched_now = True
            else:
                self._start_recording()
            return

        held_ms = (now - (self._press_started or now)) * 1000
        if self._unlatch_on_release:
            self._finish_latched()
        elif self._latched_now:
            self._latched_now = False
            if held_ms >= LATCH_HOLD_MS:  # tapped, then held and talked
                self._finish_latched()
        elif self.latched or not self._recording_active():
            return
        elif held_ms >= self.cfg.tap_threshold_ms:
            self._stop_and_transcribe()
        else:
            # Lone short tap: cancel unless it becomes a double-tap.
            self._tap_timer.start(self.cfg.double_tap_ms)

    def _finish_latched(self) -> None:
        self._last_press = None  # a hasty double-tap must not start a new session
        self._set_latched(False)
        self._stop_and_transcribe()

    def _on_chord_main(self) -> None:
        """Right Ctrl+C is copying, not talking: forget this press. After a second
        of talking it is more likely a slip, so keep the words, but don't type them:
        the key may have changed what is selected."""
        self._last_press = self._press_started = None
        if self._unlatch_on_release:
            self._unlatch_on_release = False  # keep listening hands-free
        elif self._latched_now or not self.latched:
            self._set_latched(False)
            if self._recording_active() and time.monotonic() - self._recording_since > CHORD_S:
                self._stop_and_transcribe(withhold="key")
            else:
                self._cancel_recording()

    def _set_latched(self, value: bool) -> None:
        self._latched_now = self._unlatch_on_release = False
        if value != self.latched:
            self.latched = value
            self.latched_changed.emit(value)

    # ---------- recording ----------

    def _recording_active(self) -> bool:
        return self.recorder is not None and self.recorder._stream is not None

    def _start_recording(self) -> None:
        if self.recorder is None:
            return
        self._recording_store = self.store
        self._key_up_polls = 0
        self._recording_since = time.monotonic()
        try:
            self.recorder.device = self.cfg.microphone or None
            self.recorder.start()
        except Exception as e:
            self._last_press = None
            self._note_error("microphone", e)
            self.error.emit(f"mic error: {e}")
            self.state_changed.emit("error")
            return
        self._level_timer.start()
        self.state_changed.emit("recording")
        prompt = self._wants_prompt(inject.foreground_window())
        self.prompt_here.emit(prompt)
        if prompt:  # load the writer while they talk; plain dictation never waits for it
            threading.Thread(target=self.prompts.preload, daemon=True, name="prompt-preload").start()

    def _wants_prompt(self, window: int) -> bool:
        try:
            return self.prompts.wanted(window)
        except Exception as e:  # a lookup must never stop dictation
            self._note_error("prompt", e)
            return False

    def _resting_state(self) -> str:
        return "transcribing" if self._pending else "idle"

    def _cancel_recording(self) -> None:
        """Drop the recording, if there is one. Says nothing otherwise: "idle"
        would tell people to talk to an engine that is loading or has failed."""
        self._level_timer.stop()
        self._tap_timer.stop()
        if self._recording_active():
            self.recorder.stop()
            self.state_changed.emit(self._resting_state())

    def _pump_level(self) -> None:
        if not self._recording_active():
            return
        self.level.emit(min(1.0, self.recorder.level() * 8))
        if self.recorder.silent_for() > MIC_SILENT_S:
            self._end_early("mic error: the microphone stopped sending sound")
        elif time.monotonic() - self._recording_since > MAX_RECORDING_S:
            self._end_early(f"Stopped after {MAX_RECORDING_S // 60} minutes")
        elif not self.latched and not self._tap_timer.isActive() and self.hook:
            # the screen locked or a UAC prompt opened: no key-up will come
            self._key_up_polls = 0 if self.hook.key_is_down() else self._key_up_polls + 1
            if self._key_up_polls >= KEY_UP_POLLS:
                self.hook.release_lost()
                self._stop_and_transcribe()

    def _end_early(self, why: str) -> None:
        """Stop without the user asking. Keep their words, but don't type them:
        they may be looking at something else by now."""
        self._set_latched(False)
        self._stop_and_transcribe(withhold="stopped")
        self.error.emit(why)

    def _stop_and_transcribe(self, withhold: str = "") -> None:
        self._level_timer.stop()
        if not self._recording_active():
            return
        window, focus = inject.foreground_window(), inject.focused_control()
        u = Utterance(self.recorder.stop(), self._recording_store, window, focus, self._epoch, withhold,
                      self._wants_prompt(window))
        if len(u.audio) < SAMPLE_RATE * MIN_AUDIO_S:
            self.state_changed.emit(self._resting_state())
            return
        self._pending += 1
        self.state_changed.emit("transcribing")
        threading.Thread(target=self._transcribe, args=(u,), daemon=True, name="transcribe").start()

    # ---------- worker thread ----------

    def _transcribe(self, u: Utterance) -> None:
        with self._engine_lock:
            try:
                self._work(u)
            except Exception as e:  # whatever happens, the pill must not hang on "transcribing"
                self._note_error("transcribe", e)
                u.failed = str(e) or type(e).__name__
        self._finished.emit(u)

    def _work(self, u: Utterance) -> None:
        r = self.engine.transcribe(u.audio)
        if not r.text:
            return
        u.confidence, u.incomplete = r.confidence, r.incomplete
        try:
            u.text = self.glossary.apply(r.text)
        except Exception:
            u.text = r.text  # a bad glossary entry must not eat the utterance
        if u.store is not None and u.epoch == self._epoch:
            try:
                # raw model output goes to the DB (training data must stay
                # unpolluted by glossary rewrites)
                u.saved = u.store.log(
                    u.id, u.audio, SAMPLE_RATE, r.text, r.confidence, r.language,
                    r.language_probs, r.latency_ms, r.duration_s, self.cfg.model,
                )
            except Exception as e:
                self._note_error("store", e)
                u.unsaved = str(e) or type(e).__name__
        u.audio = None
        if u.prompt:
            self._writing.emit()
            u.spoken, u.text, u.unprompted = self.prompts.make(u.text, lambda e: self._note_error("prompt", e))
        self._type(u)

    def _on_writing(self) -> None:
        if not self._recording_active():  # a new recording's UI wins
            self.state_changed.emit("writing")

    def _type(self, u: Utterance) -> None:
        allowed = lambda: not (self.effective_paused() or self._away)
        try:
            if u.withhold or not allowed():
                raise inject.NotTyped(u.withhold or "stopped")
            text = u.text
            if u.spoken:  # a prompt: one paragraph, as a line break would press Enter and send it
                from vaarthai_sidecar.promptgen import flatten

                text = flatten(u.text)
            inject.type_text(text + " ", target=u.target, focus=u.focus, allowed=allowed)
        except inject.NotTyped as e:
            u.problem = e.reason
            if not u.withhold and e.reason in ("admin", "nowhere"):
                self._note_error("typing", e)
        except Exception as e:
            u.problem = "nowhere"
            self._note_error("typing", e)

    # ---------- back on the Qt thread ----------

    def _on_finished(self, u: Utterance) -> None:
        self._pending -= 1
        if u.text:
            self.last_entry = Entry(u.id, u.text, confidence=u.confidence, saved=u.saved, spoken=u.spoken)
            self.session.add(self.last_entry)
            self.dictated.emit(self.last_entry)
            self.history_changed.emit()
            QTimer.singleShot(1700, self._check_glossary)  # after the result has been shown
        # the user may already be dictating the next one; don't clobber its
        # "recording" UI. The text is in the session history either way.
        busy = self._recording_active()
        if u.failed:
            self.error.emit(f"transcribe failed: {u.failed}")
            if not busy:
                self.state_changed.emit("transcribing" if self._pending else "error")
        elif u.problem:
            self.undelivered.emit(self.last_entry, u.problem)
            if not busy:
                self.state_changed.emit("transcribing" if self._pending else "error")
        elif u.incomplete:
            self.error.emit("part of the recording failed")
            if not busy:
                self.state_changed.emit("transcribing" if self._pending else "error")
        elif u.unprompted:
            self.error.emit(f"no prompt, typed as you said it: {u.unprompted}")
            if not busy:
                self.state_changed.emit("transcribing" if self._pending else "error")
        elif not busy:
            self.result.emit(u.text, u.confidence if u.confidence is not None else -1.0)
            self.state_changed.emit("transcribing" if self._pending else "done")
        if u.unsaved:
            self.error.emit(f"couldn't save that recording: {u.unsaved}")

    # ---------- pause ----------

    def effective_paused(self) -> bool:
        return self.paused or self.fs_paused

    def set_paused(self, value: bool) -> None:
        self.paused = value
        if value:
            self._set_latched(False)
            self._cancel_recording()
        self.paused_changed.emit(self.effective_paused())

    def toggle_pause(self) -> None:
        """What the Pause/Resume buttons do: "Resume" always resumes, also when a
        fullscreen app caused the pause (until that app is left)."""
        if not self.effective_paused():
            self.set_paused(True)
            return
        self._fs_override = self.fs_paused
        self.fs_paused = False
        self.set_paused(False)

    def _poll_fullscreen(self) -> None:
        away = fullscreen.user_is_away()
        if away and not self._away and self._recording_active():
            self._set_latched(False)
            self._stop_and_transcribe(withhold="stopped")  # nobody is there to see it typed
        self._away = away
        fs = self.cfg.auto_pause_fullscreen and fullscreen.foreground_is_fullscreen()
        if not fs:
            self._fs_override = False
        fs = fs and not self._fs_override
        if fs != self.fs_paused:
            self.fs_paused = fs
            if fs:
                self._set_latched(False)
                self._stop_and_transcribe(withhold="stopped")  # keep the words, type nothing over the video
            self.paused_changed.emit(self.effective_paused())

    # ---------- microphone ----------

    def microphones(self, rescan: bool = False) -> tuple[list[str], str]:
        """(names to choose from, name of the Windows default)."""
        try:
            from vaarthai_sidecar import record

            if rescan and not self._recording_active():
                record.rescan()
            return record.microphones(), record.default_microphone()
        except Exception:
            return [], ""  # no input device, or audio is unavailable

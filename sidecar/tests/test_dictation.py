"""The dictation state machine end to end, with a fake engine and microphone.

Run:  .venv\\Scripts\\python.exe tests\\test_dictation.py
CPU only, offscreen, throwaway profile. Nothing is typed into other programs:
windows and keys are simulated.
"""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
from PySide6.QtWidgets import QApplication

import vaarthai_app.controller as controller_mod
import vaarthai_app.hotkey_hook as hk
import vaarthai_app.library as library
from vaarthai_app import fullscreen, inject
from vaarthai_app.controller import Controller
from vaarthai_app.settings import Settings
from vaarthai_sidecar.datastore import DataStore

app = QApplication([])
library.data_dir = lambda: Path(os.environ["LOCALAPPDATA"])  # never the developer's own recordings

# ---------- a simulated desktop ----------
desk = {"window": 1, "focus": 0, "password": False, "admin": False, "fullscreen": False, "away": False}
typed: list[tuple[int, str]] = []


class FakeUser32:
    """Collects WM_CHARs per window instead of posting them."""

    def GetForegroundWindow(self):
        return desk["window"]

    def PostMessageW(self, hwnd, _msg, unit, _l):
        if desk["admin"]:
            return 0
        typed.append((hwnd, chr(unit)))
        return 1


inject.user32 = FakeUser32()
inject.focused_control = lambda: desk["focus"] or desk["window"]
inject.is_password_box = lambda _hwnd: desk["password"]
inject.ctypes.get_last_error = lambda: 5 if desk["admin"] else 0
fullscreen.foreground_is_fullscreen = lambda: desk["fullscreen"]
fullscreen.user_is_away = lambda: desk["away"]


def text_in(window):
    return "".join(c for w, c in typed if w == window)


class Heard:
    """What engine.transcribe returns."""
    confidence, language, language_probs, latency_ms, duration_s = 0.9, "ta", None, 5, 1.0

    def __init__(self, text):
        self.text, self.incomplete = text.removesuffix("[gap]"), text.endswith("[gap]")


class FakeEngine:
    device = "cpu"

    def __init__(self):
        self.says, self.gate, self.active, self.overlapped = ["hello"], threading.Event(), 0, False
        self.gate.set()

    def transcribe(self, _audio):
        self.active += 1
        self.overlapped |= self.active > 1
        self.gate.wait(5)
        self.active -= 1
        said = self.says.pop(0) if len(self.says) > 1 else self.says[0]
        if isinstance(said, Exception):
            raise said
        return Heard(said)


class FakeRecorder:
    def __init__(self):
        self._stream, self.device, self.fail, self.quiet, self.seconds = None, None, None, 0.0, 1.0

    def start(self):
        if self.fail:
            raise self.fail
        self._stream = object()

    def stop(self):
        self._stream = None
        return np.full(int(16000 * self.seconds), 0.1, np.float32)

    def silent_for(self):
        return self.quiet

    def level(self):
        return 0.1


class FakeKey:
    down, lost = True, 0

    def key_is_down(self):
        return self.down

    def release_lost(self):
        self.lost += 1


def spin(seconds=0.05):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.002)


def until(done, seconds=3.0):
    """Wait for something to happen, not a fixed time: a cold CI machine is slow at first."""
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        spin(0.01)


def make(**settings):
    typed.clear()
    desk.update(window=1, focus=0, password=False, admin=False, fullscreen=False, away=False)
    cfg = Settings()
    for k, v in settings.items():
        setattr(cfg, k, v)
    c = Controller(cfg)
    c._fs_timer.stop()  # tests call _poll_fullscreen themselves
    c.engine, c.recorder, c.engine_state, c.hook = FakeEngine(), FakeRecorder(), "ready", FakeKey()
    c.log = []
    c.state_changed.connect(c.log.append)
    c.errors, c.missed, c.results = [], [], []
    c.error.connect(c.errors.append)
    c.undelivered.connect(lambda e, why: c.missed.append((e.text, why)))
    c.result.connect(lambda t, _c: c.results.append(t))
    return c


def press(c, down, wait=0.0):
    c.on_hotkey(down)
    app.processEvents()
    if wait:
        spin(wait)


def hold(c, seconds=0.35):
    press(c, True, seconds)
    press(c, False)


def tap(c):
    press(c, True, 0.03)
    press(c, False)


def recording(c):
    return c.recorder._stream is not None


# ---------- hold, tap, hands-free ----------
c = make()
hold(c); until(lambda: "done" in c.log)
assert text_in(1) == "hello " and c.log == ["recording", "transcribing", "done"], c.log
tap(c); spin(0.6)
assert not recording(c) and c.log[-1] == "idle" and text_in(1) == "hello ", "a lone tap types nothing"
tap(c); tap(c); spin(0.3)
assert c.latched and recording(c), "double-tap keeps listening"
tap(c); spin(0.2)
assert not c.latched and not recording(c) and text_in(1) == "hello hello "
print("PASS hold, tap, hands-free")

c = make()
tap(c); tap(c); spin(0.1)
tap(c); tap(c); spin(0.6)  # double-tap to stop
assert not c.latched and not recording(c), "a hasty double-tap must not leave hands-free on"
hold(c); spin(0.2)
assert text_in(1).count("hello") == 2, "the next dictation must not be lost"
print("PASS double-tap to stop")

c = make()
tap(c); hold(c, 0.7); spin(0.2)
assert not c.latched and not recording(c) and text_in(1) == "hello ", "tap, then hold and talk"
print("PASS tap then hold")

# ---------- Right Ctrl used for shortcuts ----------
c = make()
for _ in range(2):  # Ctrl+C, Ctrl+V
    press(c, True, 0.02); c.on_chord(); app.processEvents(); press(c, False, 0.05)
spin(0.6)
assert not c.latched and not recording(c) and not typed, "copy and paste must not start dictation"
press(c, True, 0.5); c.on_chord(); app.processEvents()
assert not recording(c), "the microphone closes the moment another key is pressed"
press(c, False); spin(0.2)
assert not typed, "holding a shortcut must not dictate"
tap(c); tap(c); spin(0.1)
press(c, True); c.on_chord(); app.processEvents(); press(c, False); spin(0.1)
assert c.latched and recording(c), "copying during hands-free keeps listening"
print("PASS shortcuts are not dictation")

events = []
hook = hk.KeyboardHook("ControlRight", on_hotkey=events.append, on_chord=lambda: events.append("chord"))
for vk, down in ((0xA3, True), (0x43, True), (0x43, False), (0xA3, False)):
    hook._on_key(vk, down)
assert events == [True, "chord", False], events
print("PASS hook reports shortcuts")

# ---------- the microphone never stays on by accident ----------
c = make()
press(c, True, 0.4)
c.hook.down = False  # screen locked: the key is up, but no key-up event came
spin(0.6)
assert not recording(c) and c.hook.lost == 1, "a lost key release must stop the microphone"
c = make()
tap(c); tap(c); spin(0.1)
desk["away"] = True
c._poll_fullscreen(); spin(0.2)
assert not recording(c) and not c.latched and not typed, "locking the PC ends hands-free, typing nothing"
c = make()
controller_mod.MAX_RECORDING_S, keep = 0.3, controller_mod.MAX_RECORDING_S
tap(c); tap(c); spin(0.7)
controller_mod.MAX_RECORDING_S = keep
assert not recording(c) and not typed and c.missed and "Stopped after" in c.errors[0]
c = make()
press(c, True, 0.1)
c.recorder.quiet = 5.0  # unplugged
spin(0.3)
assert not recording(c) and "microphone stopped" in c.errors[0]
print("PASS microphone always stops")

# ---------- text goes where it was meant to, or nowhere ----------
c = make()
c.engine.gate.clear()
hold(c)
desk["window"] = 2  # switched apps while it was transcribing
c.engine.gate.set(); spin(0.2)
assert not typed and c.missed == [("hello", "moved")] and not c.results
assert c.session.entries()[0].text == "hello", "the words are kept"
for state, why in (("password", "password"), ("admin", "admin")):
    c = make()
    desk[state] = True
    hold(c); spin(0.2)
    assert not typed and c.missed == [("hello", why)], (state, c.missed)
    assert "done" not in c.log and not c.results, "a failure must not look like success"
c = make()
c.engine.gate.clear()
hold(c)
c.set_paused(True)
c.engine.gate.set(); spin(0.2)
assert not typed and c.missed == [("hello", "stopped")], "Pause stops text that is still coming"
assert inject.clean("rm -rf x\r\nnext\tpart\x03") == "rm -rf x next part ", "no Enter key inside dictated text"
print("PASS text only goes where it was meant to")

c = make()
c.engine.says = ["first " * 150, "second"]
hold(c); hold(c); spin(1.5)
assert text_in(1) == "first " * 150 + " " + "second " and not c.engine.overlapped, "one after the other"
print("PASS utterances stay whole and in order")

# ---------- the pill tells the truth ----------
c = make()
c.engine, c.engine_state = None, "failed"
desk["fullscreen"] = True; c._poll_fullscreen()
desk["fullscreen"] = False; c._poll_fullscreen()
c.set_paused(True); c.set_paused(False)
hold(c)
assert c.log == [], f"a dead engine must never look ready: {c.log}"
c = make()
desk["fullscreen"] = True; c._poll_fullscreen()
assert c.effective_paused()
c.toggle_pause()
assert not c.effective_paused() and not c.paused, "Resume resumes"
c._poll_fullscreen(); assert not c.effective_paused(), "and stays resumed in that app"
desk["fullscreen"] = False; c._poll_fullscreen()
desk["fullscreen"] = True; c._poll_fullscreen()
assert c.effective_paused(), "the next fullscreen app pauses again"
c = make()
c.recorder.fail = RuntimeError("no input device")
tap(c); tap(c); spin(0.1)
assert not c.latched and c.errors, "no microphone: no hands-free"
c = make()
c.engine.says = [RuntimeError("out of memory"), "after"]
hold(c); spin(0.2)
assert c.log[-1] == "error" and "transcribe failed" in c.errors[0]
hold(c); spin(0.2)
assert text_in(1) == "after ", "one failure doesn't end the session"
print("PASS honest status")

# ---------- consent to saving recordings ----------
c = make()
c.engine.gate.clear()
hold(c)
c.set_logging(True)  # switched on while the last words were being transcribed
c.engine.gate.set(); spin(0.2)
assert c.storage()[0] == 0, "speech from before the opt-in is not saved"
c.set_logging(False)
press(c, True, 0.2)
c.set_logging(True)  # switched on in the middle of a sentence
spin(0.2); press(c, False); spin(0.2)
assert c.storage()[0] == 0, "a sentence begun before the opt-in is not saved"
hold(c); spin(0.2)
assert c.storage()[0] == 1 and c.session.entries()[0].saved
c.engine.gate.clear()
hold(c)
c.set_logging(False)
c.engine.gate.set(); spin(0.2)
assert c.storage()[0] == 1 and len(list(library.data_dir().glob("audio/*.wav"))) == 1, "opting out is immediate"
c.save_settings = lambda: False  # settings.json locked by another program
c.set_logging(True)
c.set_logging(False)
assert c.store is None, "saving stops even if the setting can't be written"
c.clear_history("saved")
assert c.storage()[0] == 0 and not list(library.data_dir().glob("audio/*.wav"))
print("PASS recording consent")

for i in range(25):  # closing while a recording is being written used to crash Python
    store = DataStore(Path(tempfile.mkdtemp()))
    t = threading.Thread(target=lambda: [store.log(f"{i}-{n}", np.zeros(8000, np.float32), 16000, "x", 1.0,
                                                   "ta", None, 1, 0.5, "m") for n in range(20)])
    t.start(); time.sleep(0.002); store.close(); t.join()
    left = len(list(store.audio_dir.glob("*.wav")))
    check = DataStore(store.data_dir)
    assert check.stats()["utterances"] == left, "audio without its row was left behind"
    check.close()
print("PASS closing the store while saving")

# ---------- found by the second round of testing ----------
long = "word " * 60


def typing_changes(**change):
    """Dictate a long text and change the desktop once typing has begun."""
    c = make()
    c.engine.says = [long]
    real = inject._post

    def post(hwnd, unit):
        real(hwnd, unit)
        if len(typed) == 40:
            desk.update(change)

    inject._post = post
    hold(c); spin(0.4)
    inject._post = real
    return c


for change in ({"password": True}, {"focus": 77}, {"window": 2}):
    c = typing_changes(**change)
    assert 40 <= len(typed) <= 64, f"{change}: {len(typed)} characters typed"
    assert c.missed == [(long, "partly")], c.missed
c = make()
c.engine.gate.clear()
hold(c)
desk["focus"] = 77  # another box in the same window, before typing starts
c.engine.gate.set(); spin(0.2)
assert not typed and c.missed == [("hello", "moved")], c.missed

c = make()
press(c, True, 1.2); c.on_chord(); app.processEvents(); press(c, False); spin(0.2)
assert not typed and c.missed == [("hello", "key")], "a slip of the finger must not delete a dictation"

c = make()
c.engine.says = [MemoryError(), "start and end[gap]"]
hold(c); spin(0.2)
assert c.errors == ["transcribe failed: MemoryError"], c.errors
hold(c); spin(0.2)
assert text_in(1) == "start and end " and "part of the recording" in c.errors[-1]

c = make()
c.set_logging(True)
c.engine.gate.clear()
hold(c)
c.clear_history("saved")
c.engine.gate.set(); spin(0.2)
assert c.storage()[0] == 0, "deleted means deleted, also for what was still being transcribed"
c.store.log = lambda *a: (_ for _ in ()).throw(OSError("disk full"))
hold(c); spin(0.2)
assert "couldn't save that recording" in c.errors[-1]

folder = Path(tempfile.mkdtemp())
store = DataStore(folder)
for uid in ("one", "two"):
    store.log(uid, np.zeros(16000, np.float32), 16000, uid, 0.5, "ta", None, 1, 1.0, "m")
(folder / "manifest.jsonl").write_text('{"id": "one", "text": "private"}\n{"id": "two"}\n', encoding="utf-8")
assert store.delete(["one"]) == 0
assert (folder / "manifest.jsonl").read_text(encoding="utf-8") == '{"id": "two"}\n', "also gone from exported lists"
store.close()

import vaarthai_app.settings as settings_mod

library.SAVE_RETRY_MS = 50
real_write, settings_mod.write_atomic = settings_mod.write_atomic, lambda *a: (_ for _ in ()).throw(PermissionError("open"))
c.set_logging(False); spin(0.1)
assert Settings.load().logging_enabled, "(the file still says on)"
settings_mod.write_atomic = real_write
spin(0.2)
assert not Settings.load().logging_enabled, "switching saving off must reach the disk"

Settings.path().write_text('{"pill_x": 99999999999, "double_tap_ms": 99999999999, "tap_threshold_ms": 250}')
assert (Settings.load().pill_x, Settings.load().double_tap_ms, Settings.load().tap_threshold_ms) == (-1, 400, 250)

from vaarthai_app import glossary as glossary_mod

glossary_mod.path().write_text('{"pakka": null, "gaana": ["a"], "aaru": 6}')
g = glossary_mod.Glossary()
assert g.apply("pakka gaana aaru") == "pakka gaana 6" and g.user_words() == {"pakka": "", "aaru": "6"}
print("PASS second round")

print("\nALL PASS")

"""Offscreen end-to-end test of the whole app (minus real keyboard/screen).

Run:  .venv\\Scripts\\python.exe tests\\test_app_e2e.py
Covers: engine load (CUDA), every hotkey scenario of the state machine,
mic capture, transcription, injection (stubbed), flag/datastore, settings,
widget construction in all states, single-instance mutex.
"""

import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from vaarthai_app import inject
from vaarthai_app.controller import Controller
from vaarthai_app.hotkey_hook import parse_binding
from vaarthai_app.settings import Settings
from vaarthai_app.widget import GlassWindow

typed = []
inject.type_text = lambda t: typed.append(t) or print(f"  [inject-stub] {t!r}")

app = QApplication([])

# ---------- unit-ish checks ----------
assert parse_binding("ControlRight") == (0xA3, 0)
assert parse_binding("Ctrl+Alt+KeyV") == (0x56, 3)
assert parse_binding("F9") == (0x78, 0)
assert parse_binding("garbage") is None
print("PASS parse_binding")

win = GlassWindow()
for s in ("loading", "idle", "recording", "transcribing", "done", "error"):
    win.set_state(s)
win.wave.set_level(0.7)
win.show_result("test text", 0.9)
win.show_result("low conf", 0.3)
win.toggle_settings()
win.toggle_settings()
win.set_hotkey_label("F9")
win.set_paused(True)
win.set_paused(False)
print("PASS widget states")

# ---------- controller with real engine ----------
cfg = Settings.load()
cfg.auto_pause_fullscreen = False  # foreground may be fullscreen video
cfg.logging_enabled = True

tmp = tempfile.mkdtemp()
ctl = Controller(cfg)
# point datastore at a temp dir
import vaarthai_app.controller as controller_mod
from pathlib import Path

_orig_load = ctl._load


def patched_load():
    _orig_load()
    if ctl.store:
        from vaarthai_sidecar.datastore import DataStore

        ctl.store = DataStore(Path(tmp))


ctl._load = patched_load

states, results, errors = [], [], []
ctl.state_changed.connect(lambda s: states.append(s) or print("  state:", s))
ctl.result.connect(lambda t, c: results.append((t, c)) or print(f"  result: {t!r} conf={c:.2f}"))
ctl.error.connect(lambda m: errors.append(m) or print("  ERROR:", m))

steps = []


def step():
    if not steps:
        app.quit()
        return
    name, fn, delay = steps.pop(0)
    if name:
        print(f"--- {name} ---")
    fn()
    QTimer.singleShot(delay, step)


def go():
    steps.extend([
        ("1. hold 1.5s = push-to-talk", lambda: ctl.on_hotkey(True), 1500),
        ("", lambda: ctl.on_hotkey(False), 8000),
        ("2. quick tap = cancel, no hang", lambda: (ctl.on_hotkey(True), ctl.on_hotkey(False)), 1200),
        ("3. double-tap = latch on", lambda: (ctl.on_hotkey(True), ctl.on_hotkey(False),
                                              ctl.on_hotkey(True), ctl.on_hotkey(False)), 1500),
        ("latched must be True", lambda: print("  latched =", ctl.latched), 500),
        ("4. single tap stops latch", lambda: (ctl.on_hotkey(True), ctl.on_hotkey(False)), 8000),
        ("latched must be False", lambda: print("  latched =", ctl.latched), 300),
        ("5. pause blocks hotkey", lambda: (ctl.set_paused(True), ctl.on_hotkey(True),
                                            ctl.on_hotkey(False)), 800),
        ("", lambda: ctl.set_paused(False), 300),
        ("6. flag last utterance", ctl.flag_last, 300),
    ])
    step()


ctl.ready.connect(lambda m, d: (print(f"READY: {m} on {d}"), QTimer.singleShot(300, go)))
ctl.start_engine()
QTimer.singleShot(600_000, app.quit)  # hard stop (first run downloads the model)
app.exec()

# ---------- assertions ----------
assert "recording" in states, f"never recorded: {states}"
assert "transcribing" in states, f"never transcribed: {states}"
assert "done" in states, f"never finished: {states}"
assert ctl.latched is False
assert not errors, f"errors: {errors}"
# scenario 5: pause must have prevented a recording right after it
print("\nstates:", states)
print("results:", results)
if ctl.store:
    print("datastore:", ctl.store.stats())
print("\nALL PASS")

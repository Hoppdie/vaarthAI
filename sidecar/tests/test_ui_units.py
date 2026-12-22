"""Hotkey capture, settings and widget behaviour — CPU only, offscreen.

Run:  .venv\\Scripts\\python.exe tests\\test_ui_units.py
Uses a throwaway APPDATA, so your real settings are never touched.
"""

import json
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

import vaarthai_app.hotkey_hook as hk
from vaarthai_app.settings import Settings

app = QApplication([])

# ---------- hotkey capture: bare modifiers on release, combos on press ----------
CTRL_L, ALT_L, CTRL_R, KEY_V, F9 = 0xA2, 0xA4, 0xA3, 0x56, 0x78
held = {"mods": 0}
hk._mods_down = lambda: held["mods"]  # fake GetAsyncKeyState


def capture(events):
    got = []
    hook = hk.KeyboardHook("ControlRight", on_hotkey=lambda p: None, on_captured=got.append)
    hook.capture_next()
    for vk, down, mods in events:
        held["mods"] = mods
        hook._on_key(vk, down)
    return got, hook


got, _ = capture([(CTRL_R, True, 0), (CTRL_R, False, 0)])
assert got == ["ControlRight"], got
got, _ = capture([(CTRL_L, True, 1), (ALT_L, True, 3), (KEY_V, True, 3)])
assert got == ["Ctrl+Alt+KeyV"], got  # used to capture "ControlLeft" on the first press
got, _ = capture([(F9, True, 0)])
assert got == ["F9"], got
got, hook = capture([(CTRL_L, True, 1), (KEY_V, True, 1)])
assert got == ["Ctrl+KeyV"] and not hook._capturing
assert hk.parse_binding("Ctrl+Alt+KeyV") == (KEY_V, 3)
# after capture the release of the modifier must not trigger another capture
hook._on_key(CTRL_L, False)
assert got == ["Ctrl+KeyV"]
got, hook = capture([(0xA0, True, hk.MOD_SHIFT), (KEY_V, True, hk.MOD_SHIFT)])
assert got == [] and hook._capturing, "Shift+V is a capital V: every one typed would open the microphone"
print("PASS hotkey capture")

errors = []
h = hk.KeyboardHook("ControlRight", on_hotkey=None, on_error=errors.append)
h._fail("boom")
assert errors == ["boom"]
print("PASS hotkey error callback")

# ---------- settings: atomic save, position round-trip, bad types dropped ----------
s = Settings()
s.pill_x, s.pill_y = 120, 640
s.save()
assert not Settings.path().with_name("settings.json.tmp").exists()
assert (Settings.load().pill_x, Settings.load().pill_y) == (120, 640)
Settings.path().write_text(json.dumps({"pill_x": "left", "double_tap_ms": 350}), encoding="utf-8")
loaded = Settings.load()
assert loaded.pill_x == -1 and loaded.double_tap_ms == 350
print("PASS settings")

# ---------- widget: low-confidence nudge, position restore, hotkey error ----------
from vaarthai_app.controls import WARN
from vaarthai_app.widget import MARGIN, GlassWindow

w = GlassWindow()
w.set_state("done")
w.show_result("an ordinary sentence", 0.42)
assert not w.edit_btn.active, "good clips score 0.33 and up: no warning"
w.show_result("he is so kanjoos", 0.3)
assert w.edit_btn.active and w.edit_btn.accent == WARN, "low confidence must light the pen"
w.set_state("idle")
assert w.edit_btn.active, "nudge stays until the user acts or speaks again"
w.show_note("Learned")
assert not w.edit_btn.active, "teaching clears the nudge"
w.show_result("clear result", 0.93)
assert not w.edit_btn.active
w.show_result("doubtful", 0.3)
w.set_state("recording")
assert not w.edit_btn.active, "a new recording clears the nudge"
print("PASS low-confidence nudge")

screen = app.primaryScreen().availableGeometry()
w2 = GlassWindow()
w2.restore_position(screen.x() + 40, screen.y() + 40)
w2.show(); app.processEvents()
assert (w2.x(), w2.y()) == (screen.x() + 40 - MARGIN, screen.y() + 40 - MARGIN), w2.pos()
w3 = GlassWindow()
w3.restore_position(screen.right() + 5000, 10)  # monitor gone -> bottom centre
w3.show(); app.processEvents()
assert w3.y() > screen.center().y(), "off-screen saved position must fall back to bottom centre"
print("PASS position restore")

w.set_state("idle")
w.set_hotkey_error("couldn't register for keyboard input")
assert "Shortcut isn’t working" in w.label.text()
w.set_state("done"); w.set_state("idle")
assert "Shortcut isn’t working" in w.label.text(), "hotkey error must survive state changes"
print("PASS hotkey error display")

# ---------- starting VaarthAI twice opens the running one ----------
import time

from vaarthai_app import instance, log


class Renamed:
    """The real kernel32, with names a running VaarthAI doesn't use."""

    def __getattr__(self, name):
        real = getattr(_kernel32, name)
        if name not in ("CreateMutexW", "CreateEventW"):
            return real
        return lambda *a: real(*a[:-1], f"{a[-1]}-test-{os.getpid()}")


_kernel32, instance.kernel32 = instance.kernel32, Renamed()
shown = []
assert instance.first(lambda: shown.append(1)) is True
assert instance.first(lambda: None) is False, "two copies would run"
end = time.monotonic() + 3
while not shown and time.monotonic() < end:
    time.sleep(0.01)
assert shown == [1], "the running copy was not told to show itself"
print("PASS second start")

# ---------- the error log says what broke, never what was said ----------
import threading

hooks = sys.excepthook, threading.excepthook
sys.excepthook = lambda *a: None
log.install()


def boom():
    raise RuntimeError("my secret sentence")


t = threading.Thread(target=boom)
t.start()
t.join()
sys.excepthook, threading.excepthook = hooks
kept = log.path().read_text(encoding="utf-8")
assert "unexpected: RuntimeError at" in kept and "secret" not in kept, kept
print("PASS error log")

print("\nALL PASS")

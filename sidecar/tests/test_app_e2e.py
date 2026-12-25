"""The whole app with the real speech model: key press to typed text.

Run:  .venv\\Scripts\\python.exe tests\\test_app_e2e.py
Needs the model on disk and, to be quick, an NVIDIA GPU. Speech comes from
Windows' own voice instead of the microphone, the profile is a throwaway, the
"typing" is captured, and every network connection is refused and counted.
"""

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np

dialled = []


def refuse(self, address, *_):
    dialled.append(address)
    raise OSError("network is blocked in this test")


socket.socket.connect = socket.socket.connect_ex = refuse

SR = 16_000
SHORT = "I will come to the office late tomorrow, start without me."
LONG = [
    "The first thing we need to talk about is the budget for the new school building.",
    "My sister bought three red apples and a bag of rice from the market yesterday.",
    "Please remember to water the plants before you leave the house on Friday.",
    "The train from Chennai was delayed because of heavy rain near the coast.",
    "Our teacher asked everyone to write a short story about an old elephant.",
    "He forgot his umbrella at the restaurant and had to walk home in the storm.",
    "The last word of this very long recording is pineapple.",
]


def speak(text: str) -> np.ndarray:
    out = Path(tempfile.mkdtemp()) / "say.wav"
    script = (
        "Add-Type -AssemblyName System.Speech;"
        "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono');"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
        "$s.SetOutputToWaveFile($env:SAY_OUT, $f); $s.Speak($env:SAY_TEXT); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True,
                   env={**os.environ, "SAY_OUT": str(out), "SAY_TEXT": text})
    with wave.open(str(out)) as f:
        audio = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768
    return audio * (0.03 / float(np.sqrt(np.mean(audio**2))))


def words(text):
    return re.findall(r"[a-z]+", text.lower())


short, long = speak(SHORT), np.concatenate([speak(s) for s in LONG])
assert len(long) > SR * 31, f"only {len(long) / SR:.0f}s: too short to test the 30 s limit"

from PySide6.QtWidgets import QApplication

import vaarthai_sidecar.record as record
from vaarthai_app import fullscreen, inject
from vaarthai_app.controller import Controller
from vaarthai_app.settings import Settings


class Mic:
    """Stands in for the microphone; plays back what is in `now`."""
    now, _stream, device = short, None, None

    def start(self):
        self._stream = object()

    def stop(self):
        self._stream = None
        return Mic.now

    def silent_for(self):
        return 0.0

    def level(self):
        return 0.1


class Desk:
    window, typed = 1, []

    def GetForegroundWindow(self):
        return self.window

    def PostMessageW(self, _hwnd, _msg, unit, _l):
        self.typed.append(chr(unit))
        return 1


class Key:
    def key_is_down(self):
        return True

    def release_lost(self):
        pass


record.Recorder = Mic
desk = inject.user32 = Desk()
inject.focused_control = lambda: desk.window
inject.is_password_box = lambda _hwnd: False
fullscreen.foreground_is_fullscreen = fullscreen.user_is_away = lambda: False

app = QApplication([])
ctl = Controller(Settings())
ctl.hook = Key()
errors, results = [], []
ctl.error.connect(errors.append)
ctl.result.connect(lambda text, conf: results.append((text, conf)))


def until(done, seconds, what):
    end = time.monotonic() + seconds
    while not done():
        app.processEvents()
        assert time.monotonic() < end, f"timed out: {what}; errors: {errors}"
        time.sleep(0.005)


def dictate(audio):
    """Hold the key, let go, wait for the outcome: (typed text, seconds, confidence)."""
    Mic.now = audio
    desk.typed.clear()
    results.clear()
    ctl.on_hotkey(True)
    pause = time.monotonic() + 0.5
    until(lambda: time.monotonic() > pause, 2, "holding")
    ctl.on_hotkey(False)
    t0 = time.monotonic()
    until(lambda: results, 60, "transcribing")
    took = time.monotonic() - t0
    pause = time.monotonic() + 0.1
    until(lambda: time.monotonic() > pause, 2, "typing")
    return "".join(desk.typed), took, results[0][1]


ctl.start_engine()
until(lambda: ctl.engine_state != "loading", 180, "loading the model")
assert ctl.engine_state == "ready", errors
print(f"PASS engine ready on {ctl.engine.device} in {ctl.engine.load_s:.1f}s")

text, took, conf = dictate(short)
heard = len(set(words(SHORT)) & set(words(text))) / len(set(words(SHORT)))
print(f"  {text!r} ({took:.2f}s, confidence {conf})")
assert heard > 0.7, text
if ctl.engine.device == "cuda":
    assert took < 3.0, f"{took:.1f}s is too slow to dictate with"
print("PASS short dictation")

text, took, _ = dictate(long)
print(f"  {len(long) / SR:.0f}s spoken, {len(words(text))} words typed ({took:.2f}s)")
assert "pineapple" in words(text), f"the end of a long recording was lost: {text}"
assert "budget" in words(text) and "elephant" in words(text), text
print("PASS longer than 30 seconds")

text, _, _ = dictate((np.random.default_rng(0).standard_normal(SR * 3) * 0.01).astype(np.float32))
assert not text.strip(), f"typed {text!r} for plain noise"
print("PASS noise types nothing")

from vaarthai_sidecar.promptgen import local_ready

if local_ready() and ctl.engine.device == "cuda":
    ctl.cfg.prompt_always = True  # the built-in writer: offline, like everything else here
    asked = "Add a dark mode switch to the settings page, and remember the choice after a restart."
    text, took, _ = dictate(speak(asked))
    print(f"  prompt ({took:.1f}s): {text!r}")
    assert "\n" not in text and "dark" in words(text) and len(words(text)) > len(words(asked)), text
    assert took < 30, f"{took:.0f}s for a prompt"
    entry = ctl.last_entry
    assert entry.spoken and "\n" in entry.text, "the copy keeps its line breaks"
    ctl.cfg.prompt_always = False
    print("PASS prompt mode, built-in writer")
else:
    print("SKIP prompt mode: the built-in writer isn't downloaded, or there is no NVIDIA card")

assert not errors, errors
assert not dialled, f"tried to reach {dialled}"
print("PASS no network connection attempted")
print("\nALL PASS")

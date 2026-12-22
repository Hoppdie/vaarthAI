"""The engine's own rules: loops, silence, splitting, and starting offline.

Run:  .venv\\Scripts\\python.exe tests\\test_engine.py
CPU only; needs numpy, not PyTorch or the model.
"""

import os
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np

from vaarthai_sidecar import engine as E

SR = E.SAMPLE_RATE
rng = np.random.default_rng(1)


def noise(seconds, level):
    return (rng.standard_normal(int(SR * seconds)) * level).astype(np.float32)


# ---------- repetition loops ----------
for text in ("you eat " * 8, "I will go to the office and come back. " * 4, "no " * 9):
    assert E._is_loop(text), text
    assert not E._is_loop(E._cut_loops(text)), text
assert E._cut_loops("We met. " + "you eat " * 9 + "then left").split() == "We met. you eat then left".split()
for text in ("no, no, no, no, I said no", "very very very good", "ha ha ha ha", "", "Call me at 5 5 5 5 0 1",
             "I'll come to the office late tomorrow, start without me."):
    assert not E._is_loop(text), text
assert E._ends_in_loop([1, 2, 3, 4] * 4) and not E._ends_in_loop([1, 2, 3, 4] * 3)
assert E._ends_in_loop([9, 9, 7] + [5] * 8) and not E._ends_in_loop([5] * 7)
print("PASS loops")

# ---------- silence and steady noise are dropped, quiet speech is not ----------
assert not E._has_speech(np.zeros(SR, np.float32))
assert not E._has_speech(noise(3, 0.001)), "a quiet room"
assert not E._has_speech(noise(3, 0.03)), "a loud fan"
assert not E._has_speech(np.zeros(0, np.float32))
quiet = noise(20, 0.0005)
quiet[SR * 9 : SR * 10] += noise(1, 0.014)
assert E._has_speech(quiet), "one quiet sentence in a long pause"
print("PASS silence")

# ---------- long recordings lose nothing ----------
for seconds in (0.0, 1.0, 29.9, 30.0, 30.01, 30.3, 61.0, 95.7):
    audio = noise(seconds, 0.1)
    parts = E._split_windows(audio)
    assert np.array_equal(np.concatenate(parts), audio), f"{seconds}s: samples lost"
    assert all(len(p) <= E._WINDOW for p in parts), f"{seconds}s: Whisper would cut this off"
    assert len(parts) == 1 or len(parts[-1]) > SR * 0.4, f"{seconds}s: tail too short"
print("PASS splitting")

# ---------- offline start ----------
folder = Path(tempfile.mkdtemp())
calls = []


def fake_download(repo_id, revision=None, token=None, local_files_only=False, allow_patterns=None, max_workers=8):
    calls.append("disk" if local_files_only else "network")
    assert token is False, "no account token may be sent"
    assert local_files_only or max_workers == 1, "parallel first downloads fail on Windows"
    if local_files_only and not present[0]:
        raise FileNotFoundError("not cached")
    if not local_files_only and offline[0]:
        raise ConnectionError("no internet")
    return str(folder)


present, offline = [True], [True]
sys.modules["huggingface_hub"] = types.SimpleNamespace(snapshot_download=fake_download)
for name in E._NEEDED:
    (folder / name).touch()
assert E._model_folder("openai/whisper-large-v3") == str(folder) and calls == ["disk"], calls
present[0] = False
try:
    E._model_folder("openai/whisper-large-v3")
    raise SystemExit("a missing model with no internet must be reported")
except RuntimeError as e:
    assert "Connect to the internet" in str(e)
present[0], offline[0] = True, False
(folder / "model.safetensors").unlink()  # an interrupted download
calls.clear()
E._model_folder("openai/whisper-large-v3")
assert calls == ["disk", "network"], "an incomplete model must be fetched again"
assert os.environ["HF_HUB_DISABLE_TELEMETRY"] == "1"
setup = (Path(__file__).parents[2] / "scripts" / "setup.py").read_text(encoding="utf-8")
for repo, revision in E._REVISIONS.items():
    assert f'"{repo}", "{revision}"' in setup, f"Setup downloads another version of {repo}"
assert all(f'"{name}"' in setup for name in E._NEEDED), "Setup leaves out a file the engine needs"
print("PASS offline start")
# ---------- one bad window doesn't lose the others ----------
class OutOfMemory(RuntimeError):
    pass


emptied = []
cuda = types.SimpleNamespace(OutOfMemoryError=OutOfMemory, empty_cache=lambda: emptied.append(1))
eng = object.__new__(E.Engine)
eng._torch = types.SimpleNamespace(cuda=cuda)
script = []


def decode(_window):
    step = script.pop(0)
    if isinstance(step, Exception):
        raise step
    return step, 0.6, ("ta", 0.9, {"ta": 0.9})


eng._decode = decode
talk = noise(70, 0.0005)
for at in range(0, 70, 2):
    talk[SR * at : SR * at + SR] += noise(1, 0.05)
assert len(E._split_windows(talk)) == 3
script[:] = ["one", OutOfMemory(), "two", "three"]
r = eng.transcribe(talk)
assert (r.text, r.incomplete, emptied) == ("one two three", False, [1]), "memory was free again: nothing is missing"
script[:] = ["one", OutOfMemory(), OutOfMemory(), "three"]
r = eng.transcribe(talk)
assert (r.text, r.incomplete) == ("one three", True) and r.confidence <= E.RESCUED_CONFIDENCE
script[:] = [RuntimeError("broken")] * 3
try:
    eng.transcribe(talk)
    raise SystemExit("a complete failure must be reported")
except RuntimeError as e:
    assert str(e) == "broken"
print("PASS partial failure")
print("\nALL PASS")

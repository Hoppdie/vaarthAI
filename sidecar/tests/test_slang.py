"""Slang glossary + Teach flow, CPU only (no model, mic or GPU).

Run:  .venv\\Scripts\\python.exe tests\\test_slang.py
Uses a throwaway APPDATA, so your real glossary.json is never touched.
"""

import json
import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtWidgets import QApplication

from vaarthai_app.glossary import BUILTIN, Glossary, _path, slang_pair

app = QApplication([])

# ---------- built-in slang ----------
g = Glossary()
assert set(json.loads(_path().read_text(encoding="utf-8"))) == {"_help"}  # first-run file
assert g.apply("Machan that movie was semma") == "Dude that movie was awesome"
assert g.apply("it was vera level, pakka") == "it was next level, perfect"
assert g.apply("scene illa da") == "not happening da"
assert g.apply("Don't watch that mokka movie") == "Don't watch that lame movie"
# real English must survive untouched
assert g.apply("The scene was massive, sir") == "The scene was massive, sir"
assert g.apply("") == ""
print("PASS built-in slang")

# ---------- user glossary overrides / disables built-ins ----------
g.add("thala", "Ajith")          # user meaning wins over built-in "boss"
g.add("seri", "")                # "" switches a built-in off
g.add("Gaana", "folk song.")     # new word; key normalised
assert g.apply("Thala is here, seri") == "Ajith is here, seri"
assert g.apply("play some gaana") == "play some folk song."
assert "seri" in BUILTIN
user = json.loads(_path().read_text(encoding="utf-8"))
assert user["gaana"] == "folk song." and "_help" in user
print("PASS user overrides")

# malformed file keeps the last good mapping, including the user's own words
_path().write_text("{not json", encoding="utf-8")
os.utime(_path(), (1, 1))
assert g.apply("semma gaana") == "awesome folk song."
try:
    g.add("x", "y")
    raise AssertionError("add() must not overwrite a malformed glossary.json")
except ValueError:
    pass
assert _path().read_text(encoding="utf-8") == "{not json"
print("PASS malformed glossary")

# ---------- slang_pair: only one short replacement is learned ----------
assert slang_pair("that was sappa bro", "that was lousy bro") == ("sappa", "lousy")
assert slang_pair("Gethu, right?", "Cool, right?") == ("Gethu", "Cool")
assert slang_pair("he is so kanjoos man", "he is so stingy man") == ("kanjoos", "stingy")
assert slang_pair("i am going home", "I'm going home now") is None      # two edits
assert slang_pair("i am going", "i am going") is None                   # no edit
assert slang_pair("one two three four five", "a b c d e") is None       # too long
assert slang_pair("go there", "go there now") is None                    # insertion
print("PASS slang_pair")

# ---------- Controller.teach (no engine) ----------
os.environ["APPDATA"] = tempfile.mkdtemp()
from vaarthai_app.controller import Controller
from vaarthai_app.settings import Settings


class FakeStore:
    def __init__(self):
        self.flags = []

    def flag(self, uid, text=None):
        self.flags.append((uid, text))
        return True


cfg = Settings()
cfg.auto_pause_fullscreen = False
ctl = Controller(cfg)
ctl.store = FakeStore()
notes = []
ctl.taught.connect(notes.append)

# 1. edited the whole sentence in place: one word changed -> learned + saved
ctl._last_utterance_id, ctl._last_text = "u1", "Bro this biryani is kalakkal da"
ctl.teach("Bro this biryani is kalakkal da", "Bro this biryani is amazing da")
assert ctl.glossary.apply("kalakkal") == "amazing"
assert ctl.store.flags[-1] == ("u1", "Bro this biryani is amazing da")
assert "Learned" in notes[-1] and "training" in notes[-1]

# 2. typed just the wrong word -> learned, and the sentence is rebuilt for training
ctl._last_utterance_id, ctl._last_text = "u2", "He is a total kanjoos"
ctl.teach("kanjoos", "miser")
assert ctl.glossary.apply("Kanjoos") == "Miser"
assert ctl.store.flags[-1] == ("u2", "He is a total miser")

# 3. reworded the sentence -> training data only, nothing learned as a rule
before = dict(ctl.glossary._mapping)
ctl._last_utterance_id, ctl._last_text = "u3", "i am going to home"
ctl.teach("i am going to home", "I'm heading home now")
assert ctl.store.flags[-1] == ("u3", "I'm heading home now")
ctl.glossary.apply("x")
assert ctl.glossary._mapping == before, "a rewording must not become a glossary rule"
print("PASS Controller.teach")

print("\nALL PASS")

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

from vaarthai_app.english import is_everyday
from vaarthai_app.glossary import BUILTIN, Glossary, _path, slang_pair

app = QApplication([])

# ---------- built-in slang ----------
g = Glossary()
assert set(json.loads(_path().read_text(encoding="utf-8"))) == {"_help"}  # first-run file
assert g.apply("Machan that movie was semma") == "Dude that movie was awesome"
assert g.apply("it was vera level, pakka") == "it was next level, perfect"
assert g.apply("scene illa da") == "not happening da"
assert g.apply("Don't watch that mokka movie") == "Don't watch that lame movie"
# real English, names and addresses must survive untouched
for safe in ("Our DEI policy changed", "She graduated summa cum laude", "Datuk Seri Anwar spoke",
             "We met Thala Dhoni", "a white vetti", "Write to hr@semma.com", "see semma.in/pakka",
             "the file is pakka.txt", "a semma-good day", "SEMA rules apply", "She drives a Vauxhall Mokka"):
    assert g.apply(safe) == safe, (safe, g.apply(safe))
assert g.apply("Hey Machan, a semma movie") == "Hey Dude, an awesome movie"
assert g.apply("It was an mokka film. Semma!") == "It was a lame film. Awesome!"
assert g.apply("the accident was bayangaram") == "the accident was crazy"
assert g.apply("The scene was massive, sir") == "The scene was massive, sir"
assert g.apply("") == ""
print("PASS built-in slang")

# ---------- user glossary overrides / disables built-ins ----------
g.add("gethu", "stylish")        # user meaning wins over built-in "cool"
g.add("aama", "")                # "" switches a built-in off
g.add("Gaana", "folk song.")     # new word; key normalised
g.add("thala", "Ajith")          # the user's own words apply whatever the capitals
assert g.apply("Gethu look, aama") == "Stylish look, aama"
assert g.apply("we saw Thala") == "we saw Ajith"
assert g.apply("play some gaana") == "play some folk song."
assert "aama" in BUILTIN
g.remove("aama")
assert g.apply("aama") == "yes", "removing the user's entry brings the built-in back"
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

# ---------- everyday English is never learned as a rule ----------
for word in ("him", "is", "was", "going", "friend's", "don't", "in the", "2"):
    assert is_everyday(word), word
for word in ("kanjoos", "semma", "Priya", "machan da", "வணக்கம்"):
    assert not is_everyday(word), word
print("PASS everyday English")

# ---------- Controller.teach (no engine) ----------
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
import vaarthai_app.library as library
from pathlib import Path
from vaarthai_app.controller import Controller
from vaarthai_app.history import Entry
from vaarthai_app.settings import Settings

library.data_dir = lambda: Path(os.environ["LOCALAPPDATA"])  # never the developer's own recordings


class FakeStore:
    def __init__(self, *saved):
        self.saved, self.flags = set(saved), []

    def flag(self, uid, text=None):
        if uid not in self.saved:
            return False
        self.flags.append((uid, text))
        return True


cfg = Settings()
cfg.auto_pause_fullscreen = False
ctl = Controller(cfg)
ctl.store = FakeStore("u1", "u2", "u3")
notes = []
ctl.taught.connect(notes.append)


def said(uid, text):
    ctl.last_entry = Entry(uid, text)
    ctl.session.add(ctl.last_entry)


# 1. edited the whole sentence in place: one word changed -> learned + saved
said("u1", "Bro this biryani is kalakkal da")
ctl.teach("Bro this biryani is kalakkal da", "Bro this biryani is amazing da", "u1")
assert ctl.glossary.apply("kalakkal") == "amazing"
assert ctl.store.flags[-1] == ("u1", "Bro this biryani is amazing da")
assert "Learned" in notes[-1] and "training" in notes[-1]
assert ctl.session.get("u1").text == "Bro this biryani is amazing da" and ctl.session.get("u1").fixed

# 2. typed just the wrong word -> learned, and the sentence is rebuilt for training
said("u2", "He is a total kanjoos")
ctl.teach("kanjoos", "miser")
assert ctl.glossary.apply("kanjoos") == "miser"
assert ctl.store.flags[-1] == ("u2", "He is a total miser")

# 3. reworded the sentence -> training data only, nothing learned as a rule
before = dict(ctl.glossary._mapping)
said("u3", "i am going to home")
ctl.teach("i am going to home", "I'm heading home now", "u3")
assert ctl.store.flags[-1] == ("u3", "I'm heading home now")
ctl.glossary.apply("x")
assert ctl.glossary._mapping == before, "a rewording must not become a glossary rule"

# 4. everyday words: the sentence is fixed, later English is left alone
said("u4", "I told him it is fine")
ctl.teach("I told him it is fine", "I told her it is fine", "u4")
ctl.teach("is", "was")
assert ctl.glossary.apply("I told him it is fine") == "I told him it is fine"
assert "Learned" not in notes[-1] and "training" not in notes[-1], "u4 was never saved: don't claim it"

# 5. dictated again while the dialog was open: the fix belongs to the one on screen
said("u5", "that was sothappal")
said("u6", "see him later")
ctl.teach("that was sothappal", "that was a mess", "u5")
assert ctl.session.get("u5").text == "that was a mess"
assert ctl.session.get("u6").text == "see him later" and ctl.last_entry.id == "u6"
print("PASS Controller.teach")

print("\nALL PASS")

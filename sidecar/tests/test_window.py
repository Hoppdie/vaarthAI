"""The full window against the real controller, glossary and data store, with no engine.

Offscreen, throwaway APPDATA, and a data folder inside a temp directory.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "new", "sidecar") if "window-designer" in HERE else os.path.join(HERE, ".."))

from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QAccessible, QGuiApplication, QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QLineEdit, QPlainTextEdit, QTabBar, QWidget)

app = QApplication([])

import vaarthai_app.controller as controller
import vaarthai_app.library as library
import vaarthai_app.inject as inject
import vaarthai_app.window.bridge as bridge
from vaarthai_app.__main__ import prettify
from vaarthai_app.glossary import BUILTIN, Glossary, key_of
from vaarthai_app.history import Entry, SessionHistory
from vaarthai_app.settings import Settings
from vaarthai_app.widget import GlassWindow
from vaarthai_app.window import FullWindow
from vaarthai_app.window.dialogs import ConfirmDialog, FixDialog
from vaarthai_app.window.problems import explain

DATA = Path(tempfile.mkdtemp()) / "data"
library.data_dir = bridge.data_dir = lambda: DATA  # never the real recordings
typed = []
inject.type_text = lambda text, **_: typed.append(text)


def pump(ms=0):
    end = time.monotonic() + ms / 1000
    while True:
        app.processEvents()
        app.sendPostedEvents(None, QEvent.DeferredDelete)
        if time.monotonic() >= end:
            return


class FakeHook:
    def __init__(self):
        self.calls = []

    def capture_next(self):
        self.calls.append("capture")

    def cancel_capture(self):
        self.calls.append("cancel")


class FakeResult:
    def __init__(self, text, confidence=0.9):
        self.text, self.confidence, self.incomplete = text, confidence, False
        self.language, self.language_probs, self.latency_ms, self.duration_s = "ta", None, 700, 2.0


class FakeEngine:
    device = "cuda"

    def transcribe(self, _audio):
        return self.next


cfg = Settings()
cfg.auto_pause_fullscreen = False
ctl = controller.Controller(cfg)
ctl.engine, ctl.engine_state = FakeEngine(), "ready"
ctl.microphones = lambda rescan=False: (["Mic A", "Mic B"], "Mic A")
hook, pill, full = FakeHook(), GlassWindow(), FullWindow()
bridge.connect(full, pill, ctl, cfg, hook, prettify)
full.resize(1100, 720)
full.open()
full.resize(1100, 720)
pump()
AUDIO = np.zeros(16000, np.float32)


def say(text, confidence=0.9):
    ctl.engine.next = FakeResult(text, confidence)
    ctl._pending += 1
    ctl._transcribe(controller.Utterance(AUDIO, ctl.store, 0, 0, 0))
    pump()


# ---------- it is an ordinary window, unlike the pill ----------
flags = full.windowFlags()
assert full.isWindow() and flags & Qt.WindowMaximizeButtonHint and flags & Qt.WindowMinimizeButtonHint
assert not flags & Qt.WindowDoesNotAcceptFocus and (flags & Qt.WindowType_Mask) == Qt.Window
print("PASS ordinary window")

# ---------- saving off: a dictation is listed, and nothing reaches the disk ----------
say("Machan that was semma")
assert typed[-1] == "Dude that was awesome "
assert full.home.last_text.text() == "Dude that was awesome"
assert [e.text for e in full.history._session] == ["Dude that was awesome"]
full.go("history")
full.history.scope.select("saved")
pump()
assert full.history.empty.title.text() == "Recordings are off"
full.go("settings")
pump()
assert not DATA.exists(), "looking at History must not create the data folder"
left = {p.name for p in Path(os.environ["APPDATA"]).rglob("*") if p.is_file()}
assert left <= {"settings.json", "glossary.json"}, left
assert all("awesome" not in p.read_text(encoding="utf-8") for p in Path(os.environ["APPDATA"]).rglob("*.json"))
print("PASS nothing stored while saving is off")

# ---------- switching saving on is visible everywhere, and off again ----------
full.settings.saving.click()
pump()
assert cfg.logging_enabled and ctl.store and pill.logging.is_checked()
say("He is a total kanjoos", 0.4)
assert full.history._session[0].saved and full.history._saved_total == 1
assert len(list((DATA / "audio").glob("*.wav"))) == 1
say("scene illa da")
full.settings.saving.click()
pump()
assert not cfg.logging_enabled and ctl.store is None and not pill.logging.is_checked()
say("that is lousu")
assert len(list((DATA / "audio").glob("*.wav"))) == 2 and full.history._saved_total == 2
assert full.history._saved[0].text == "not happening da", "saved rows show what was typed, not the raw output"
full._show_history("saved")
full.history.search.setText("kanjoos")
pump(260)
assert [e.text for e in full.history._saved] == ["He is a total kanjoos"] and full.history._saved_total == 2
full.history.search.clear()
pump(260)
print("PASS saving on and off")

# ---------- fix an older one from History: the word is learned, that recording is corrected ----------
entry = next(e for e in full.history._session if "kanjoos" in e.text)
full._fix(entry)
pump()
d = full.findChild(FixDialog)
assert not d.save.isEnabled()
d.editor.setPlainText("He is a total miser")
assert d.save.isEnabled() and "miser" in d.learn.text() and "kanjoos" in d.learn.text()
QTest.keyClick(d.editor, Qt.Key_Return)
pump()
assert ctl.glossary.apply("Kanjoos") == "Miser"
assert full.dictionary._user["kanjoos"] == "miser"
fixed = next(e for e in full.history._session if e.id == entry.id)
assert fixed.text == "He is a total miser" and fixed.fixed
assert next(e for e in full.history._saved if e.id == entry.id).fixed
# learn unticked: sentence only
entry = next(e for e in full.history._session if e.text == "that is lousu")
full._fix(entry)
pump()
d = full.findChild(FixDialog)
d.editor.setPlainText("that is silly")
assert not d.learn.isHidden()
d.learn.setChecked(False)
d._submit()
pump()
assert "lousu" not in full.dictionary._user
assert next(e for e in full.history._session if e.id == entry.id).text == "that is silly"
assert full.home.last_text.text() == "that is silly"
print("PASS fix from History")

# ---------- delete one saved, delete all ----------
full.history.scope.select("session")
target = next(e for e in full.history._session if e.fixed and e.saved)
full.history._on_action("delete", target)
pump()
ask = full.findChild(ConfirmDialog)
assert ask, "deleting a recording asks first"
ask.accept()
pump()
assert target.id not in [e.id for e in full.history._session] and full.history._saved_total == 1
assert not (DATA / "audio" / f"{target.id}.wav").exists()
assert b"miser" not in (DATA / "vaarthai.db").read_bytes(), "deleted text must not survive in the file"
(DATA / "manifest.jsonl").write_text("{}", encoding="utf-8")
full.history.clear_requested.emit("saved")
pump()
assert not list((DATA / "audio").glob("*")) and not (DATA / "manifest.jsonl").exists()
assert full.history._saved_total == 0 and [e.saved for e in full.history._session] == [False, False]
full.history.clear_requested.emit("session")
pump()
assert full.history._session == [] and ctl.last_entry is None and pill.last_text == ""
assert full.home.copy.isHidden(), "Home must not keep showing a deleted dictation"
print("PASS delete")

# ---------- dictionary ----------
page = full.dictionary
full.go("dictionary")
page.add.heard.setText("  Gaana. ")
page.add.meaning.setText("folk song")
QTest.keyClick(page.add.meaning, Qt.Key_Return)
pump()
assert ctl.glossary.apply("play gaana") == "play folk song", ctl.glossary.apply("play gaana")
assert full.focusWidget() is page.add.heard, full.focusWidget()
page._edit("gaana")
pump()
page.word_saved.emit("gaana", "gana", "song")
pump()
assert ctl.glossary.user_words().get("gana") == "song" and "gaana" not in ctl.glossary.user_words()
cell = next(c for c in page._cells if c.word == "aama")
cell.click()
pump()
assert ctl.glossary.apply("aama") == "aama" and page._cells and cell in page._cells, "switching must not rebuild the list"
cell.click()
pump()
assert ctl.glossary.apply("aama") == "yes" and "aama" not in ctl.glossary.user_words()
full.activateWindow()
page._remove("gana", "song")
pump()
assert full.focusWidget().accessibleName().startswith("Edit"), full.focusWidget()
assert "gana" not in ctl.glossary.user_words()
QTest.keyClick(full, Qt.Key_Z, Qt.ControlModifier)
pump()
assert ctl.glossary.user_words().get("gana") == "song", "Ctrl+Z brings a removed word back"
help_kept = json.loads((Path(os.environ["APPDATA"]) / "VaarthAI" / "glossary.json").read_text(encoding="utf-8"))
assert "_help" in help_kept
(Path(os.environ["APPDATA"]) / "VaarthAI" / "glossary.json").write_text("{oops", encoding="utf-8")
page.word_saved.emit("", "x", "y")
pump()
assert not page.problem.isHidden() and not page.mine.isEnabled()
(Path(os.environ["APPDATA"]) / "VaarthAI" / "glossary.json").unlink()
app.sendEvent(full, QEvent(QEvent.WindowActivate))
pump()
assert page.problem.isHidden() and page.mine.isEnabled()
g = Glossary()
g.add("வார்த்தை", "word")
assert g.apply("இது வார்த்தை, சரி") == "இது word, சரி", "Tamil words that end in a vowel sign must match"
assert key_of(" Vera   Level! ") == "vera level"
print("PASS dictionary")

# ---------- changing the key from the keyboard: Space must not restart the capture ----------
full.go("settings")
pump()
key = full.settings.key
key.setFocus(Qt.TabFocusReason)
QTest.keyClick(key, Qt.Key_Space)
assert key.listening and hook.calls[-1] == "capture"
cfg.hotkey = "Space"
ctl.hotkey_captured.emit("Space")  # what the global hook does on the press
QTest.keyClick(key, Qt.Key_Space)  # and the same press reaching Qt afterwards
assert not key.listening and key.text() == "Space", key.text()
QTest.keyClick(key, Qt.Key_Space)
assert key.listening
QTest.keyClick(key, Qt.Key_Escape)
assert not key.listening and hook.calls[-1] == "cancel" and full.isVisible()
cfg.hotkey = "ControlRight"
ctl.hotkey_captured.emit("ControlRight")
print("PASS key capture")

# ---------- text typed by the app itself must not operate the window ----------
pick = full.settings.microphone


def dictate_into(widget, text):
    for ch in text:
        app.sendEvent(widget, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, ch))
        app.sendEvent(widget, QKeyEvent(QEvent.KeyRelease, 0, Qt.NoModifier, ch))


before = pick.currentIndex()
dictate_into(pick, "Mic B ")
assert pick.currentIndex() == before
full.settings.saving.setFocus()
dictate_into(full.settings.saving, "yes save it ")
assert not cfg.logging_enabled
full.go("home")
dictate_into(full.home.practice, "hello there ")
assert full.home.practice.toPlainText() == "hello there "
print("PASS dictating into the window")

# ---------- microphone, pause, errors ----------
pick.setCurrentIndex(2)
pick.activated.emit(2)
assert Settings.load().microphone == "Mic B" and full.home.mic_fact.text() == "Mic B"
ctl.microphones = lambda rescan=False: (["Mic A"], "Mic A")
full.settings.again.click()
assert "not connected" in pick.currentText() and full.home.mic_fact.text() == "Mic A"
full.home.status.engine_ok = True
full.home.status.refresh()
full.home.status.button.click()
assert ctl.paused and full.settings.pause.text() == "Resume"
full.settings.pause.click()
assert not ctl.paused
from vaarthai_app.diagnostics import error_info
ctl.last_error = error_info("typing", RuntimeError(f"secret words {Path.home()}"), ctl._private)
ctl.error.emit(f"typing failed: secret words {Path.home()}")
pump()
shown = full.help.details.text() + full.home.status.title.text() + full.home.status.detail.text()
assert "typing" in shown and "secret" not in shown and str(Path.home()) not in shown, shown
assert not full.help.report.isHidden()
link = bridge.FORM_URL = "https://docs.google.com/forms/d/e/" + "A" * 30 + "/viewform"
bridge.FORM_ENTRIES = {"kind": "entry.1", "details": "entry.2"}
import vaarthai_app.window.dialogs as dialogs
went = []
dialogs.QDesktopServices = type("Q", (), {"openUrl": staticmethod(lambda u: went.append(u.toString()))})
full.report_requested.emit()
pump()
ask = full.findChild(dialogs.ReportDialog)
assert ask and not went, "nothing opens before the choice"
assert ask.details.toPlainText() == full.help.details.text()
next(b for b in ask.findChildren(QAbstractButton) if b.text() == "Open without details").click()
pump()
assert went == [link]
assert explain("engine failed: OSError: [WinError 4551] blocked")[0] == "Windows blocked a file VaarthAI needs"
ctl.undelivered.emit(Entry("z", "x"), "admin")
pump()
assert "won’t let VaarthAI type" in full.home.status.title.text()
d = FixDialog(full, "q", "I gave him the book", False)
d.editor.setPlainText("I gave her the book")
assert d.learn.isHidden(), "an everyday word must not be offered as a rule"
d.reject()
ctl.hotkey_failed.emit("couldn't register")
pump()
assert full.home.status.title.text() == "Shortcut isn’t working"
print("PASS microphone, pause, errors")

# ---------- keyboard and screen reader: every stop has a name, a role and is reachable ----------
ctl.session.add(Entry("b", "two", time.time() - 9, 0.3))
ctl.session.add(Entry("a", "one", time.time()))
ctl.history_changed.emit()
full.show_result(Entry("a", "one", time.time()))
full.show_checklist(True)
full.activateWindow()
pump()
for i, section in enumerate(("home", "history", "dictionary", "settings", "help")):
    QTest.keyClick(full, Qt.Key_1 + i, Qt.ControlModifier)
    pump()
    assert full.sections.currentIndex() == i
    seen, start = [], full.sections
    start.setFocus(Qt.TabFocusReason)
    for _ in range(200):
        QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
        w = app.focusWidget()
        if w is start or w in seen:
            break
        seen.append(w)
    wanted = [w for w in full.findChildren(QWidget) if w.isVisible() and w.isEnabled()
              and w.focusPolicy() & Qt.TabFocus and w is not start and w.focusProxy() is None]
    missed = [w for w in wanted if w not in seen and not type(w).__name__ == "_Segment"]
    assert not missed, (section, missed)
    for w in seen:
        face = QAccessible.queryAccessibleInterface(w)
        assert face.text(QAccessible.Name).strip(), (section, w)
        assert face.role() not in (QAccessible.Client, QAccessible.NoRole), (section, w, face.role())
    print(f"  {section}: {len(seen)} stops:", "; ".join(
        f"{QAccessible.queryAccessibleInterface(w).text(QAccessible.Name)[:38]} [{QAccessible.queryAccessibleInterface(w).role().name}]"
        for w in seen[:14]))
full.go("dictionary")
pump()
first = next(c for c in page._cells if c.focusPolicy() == Qt.StrongFocus)
first.setFocus(Qt.TabFocusReason)
QTest.keyClick(first, Qt.Key_Down)
QTest.keyClick(app.focusWidget(), Qt.Key_Right)
assert page._cells.index(app.focusWidget()) == 1 + -(-len(page._cells) // page._columns)
assert sum(c.focusPolicy() == Qt.StrongFocus for c in page._cells) == 1
rows = QAccessible.queryAccessibleInterface(full.history.list)
assert rows.childCount() == 2 and "Check this one" in rows.child(1).text(QAccessible.Name), rows.child(1).text(QAccessible.Name)
print("PASS keyboard and names")

# ---------- history list keys ----------
full.go("history")
full.history.list.setFocus(Qt.TabFocusReason)
QTest.keyClick(full.history.list, Qt.Key_Down)
QTest.keyClick(full.history.list, Qt.Key_Return)
assert QGuiApplication.clipboard().text() == "two"
QTest.keyClick(full.history.list, Qt.Key_F2)
pump()
assert full.findChild(FixDialog)
full.findChild(FixDialog).reject()
pump()
row = full.history.list.visualRect(full.history.list.rows.index(0, 0))
box = full.history.list.itemDelegate().buttons(row, full.history.list.rows.index(0, 0))["copy"]
QTest.mouseClick(full.history.list.viewport(), Qt.LeftButton, Qt.NoModifier, box.center())
assert QGuiApplication.clipboard().text() == "one"
assert SessionHistory(2).entries() == []
print("PASS list keys and clicks")

# ---------- closing hides, place is remembered ----------
full.activateWindow()
pump()
QTest.keyClick(full, Qt.Key_F11)
pump()
assert full.isMaximized()
QTest.keyClick(full, Qt.Key_W, Qt.ControlModifier)
assert full.windowTitle() == "History - VaarthAI"
assert not full.isVisible() and Settings.load().window_place
again = FullWindow()
again.restore_place(Settings.load().window_place)
assert again.isMaximized() or again.windowState() & Qt.WindowMaximized
print("PASS close and reopen")
print("\nALL PASS")

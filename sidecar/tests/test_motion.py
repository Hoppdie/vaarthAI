"""Motion: interruptible values, hover route, panel growth, reduced motion — CPU only, offscreen.

Run:  .venv\\Scripts\\python.exe tests\\test_motion.py
Time is stepped by hand, so results don't depend on how busy the machine is.
"""

import os
import sys
import tempfile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["APPDATA"] = tempfile.mkdtemp()
os.environ["LOCALAPPDATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

import vaarthai_app.motion as motion
from vaarthai_app.widget import GlassWindow

app = QApplication([])
clock = motion.clock
now = [100.0]
motion.perf_counter = lambda: now[0]
motion.animations_enabled = lambda: True     # whatever this machine is set to
import vaarthai_app.controls as controls
import vaarthai_app.indicators as indicators
indicators.animations_enabled = lambda: motion.animations_enabled()


def step(n=1, ms=16):
    for _ in range(n):
        now[0] += ms / 1000
        if clock.running:
            clock._timer.stop(); clock._timer.start()     # never fires on its own in here
            clock._tick()


def settle():
    for _ in range(200):
        step()
        if not clock._moving:                # loops (waveform, spinner) may go on
            step()
            return
    raise AssertionError(f"still moving after 3 s: {clock._moving} {clock._loops}")


def pointer(w, widget, x=None):
    """Pointer move through platform window -> widget, as Windows delivers it."""
    c = widget.rect().center()
    pt = widget.mapTo(w, QPoint(c.x() if x is None else x, c.y()))
    if not w.underMouse():
        at = QPointF(pt)
        app.sendEvent(w.windowHandle(), QEnterEvent(at, at, QPointF(w.mapToGlobal(pt))))
    QTest.mouseMove(w.windowHandle(), pt)


def pointer_out(w):
    app.sendEvent(w.windowHandle(), QEvent(QEvent.Leave))


# ---------- one value: continuous, never past the target, stops the clock ----------
box = QWidget(); box.show()
v = motion.Eased(box, lambda: None)
path = [0.0]
v.to(1.0, 0.16)
for i in range(60):
    if i in (3, 5, 6, 9):                    # flick in and out
        v.to(0.0 if v.target else 1.0, 0.16)
    if i == 12:
        v.to(1.0, 0.16)
    step(); path.append(v.value)
assert v.value == 1.0 and not clock.running
assert all(0 <= x <= 1 for x in path), "overshoot"
assert max(abs(a - b) for a, b in zip(path, path[1:])) < 0.27, "jump"
v.to(0.0, 0.16)
step(); a = v.value; v.to(1.0, 0.16); step()
assert v.value > a, "a reversal must answer on the very next frame"
settle()
landed = []
v.to(0.0, 0.16, lambda: landed.append("gone")); step(2); v.to(1.0, 0.16); settle()
assert not landed, "an interrupted motion must not run its arrival"
v.to(0.0, 0.2); step(1, ms=900)
assert v.value > 0.2, "a stall must not swallow the motion"
box.hide(); settle()
assert v.value == 0.0 and not clock.running, "hidden widgets land and release the clock"
print("PASS eased value")

# ---------- hover reaches a window that never has focus, and dies out ----------
other = QWidget(); other.show()
w = GlassWindow(); w.show(); w.set_ready_hint("large-v3", "cuda"); w.set_state("idle")
other.activateWindow(); app.processEvents(); settle()
assert not w.isActiveWindow()
pointer(w, w.menu_btn)
assert w.menu_btn.feedback.hover.target == 1 and w.pill.light.target == 1
step(2); half = w.menu_btn.feedback.hover.value
assert 0.1 < half < 0.9, half
pointer(w, w.label)                          # button left, pill still lit
assert w.menu_btn.feedback.hover.target == 0 and w.pill.light.target == 1
step(); assert w.menu_btn.feedback.hover.value < half
settle()
assert abs(w.pill._light_x.value - w.label.mapTo(w.pill, w.label.rect().center()).x()) < 1
pointer_out(w); assert w.pill.light.target == 0
settle(); assert w.pill.light.value == 0
assert not w.isActiveWindow(), "hovering must not take focus"
print("PASS hover route")

# ---------- label: outgoing text fades, unseen text is never faded from ----------
w.set_state("transcribing"); settle()
w.label.setText("never seen"); w.show_result("a result", 0.9); w.set_state("done")
assert [x.text for x in w.label._fade._layers] == ["Writing in English…", "a result"]
settle(); w.set_state("idle"); settle()
assert not clock.running, "idle must hold no timer"
assert w.label.text() == "Hold Right Ctrl to talk" and not w.flag_btn.isVisible() and w.edit_btn.isVisible()
w.set_state("recording"); step(4); w.set_state("idle"); settle()     # lone tap, cancelled
assert not w.wave.isVisible() and w.label._fade._layers[-1].alpha.value == 1
print("PASS label and waveform")

# ---------- panel: the pill never moves, whatever interrupts it ----------
home = w.mapToGlobal(w.pill.pos()); tall = w.height()


def frames(n):
    for _ in range(n):
        step()
        assert w.mapToGlobal(w.pill.pos()) == home, "the pill moved"


w.toggle_settings(); frames(6)
assert 0 < w._grow.value < 1 and not w.panel.isVisible()
w.toggle_settings(); at = w._grow.value; frames(1)
assert at - 0.2 < w._grow.value < at, "closing starts from where opening got to"
w.toggle_settings(); frames(60)
assert w.settings_open and w.panel.isVisible() and w._content is None
w.keychip.click(); assert w.keychip.listening
step(2); assert w.keychip._words._layers[-1].color.target == w.keychip.LISTENING
cancelled = []; w.bind_cancelled.connect(lambda: cancelled.append(1))
w.toggle_settings(); assert cancelled and not w.keychip.listening
assert w.keychip._words._layers[-1].text == "Right Ctrl"
assert w.keychip._words._layers[-1].color.target == controls.TEXT_HI, "the old red must not come back"
frames(5)
# dragging while the panel is still closing keeps the same grip on the pill
grip = home + QPoint(120, 20)
QTest.mousePress(w.label, Qt.LeftButton, pos=w.label.mapFromGlobal(grip))
settle()
assert w.height() == tall and not w.panel.isVisible() and w.mapToGlobal(w.pill.pos()) == home
assert w._drag_at == grip - w.pos()
QTest.mouseRelease(w.label, Qt.LeftButton)
settle(); print("PASS panel")

# ---------- switch: release inside toggles, sliding off cancels ----------
w.toggle_settings(); settle()
got = []; w.logging.toggled.connect(got.append)
QTest.mouseClick(w.logging, Qt.LeftButton); settle()
assert got == [True] and w.logging.is_checked() and w.logging.knob == 1
QTest.mousePress(w.logging, Qt.LeftButton); step(5); assert w.logging.feedback.press.value > 0.5
QTest.mouseRelease(w.logging, Qt.LeftButton, pos=QPoint(-30, 5)); settle()
assert got == [True] and w.logging.feedback.press.value == 0
w.toggle_settings(); settle(); QTest.mouseClick(w.logging, Qt.RightButton); settle()
assert got == [True], "right-click must not toggle"
print("PASS switch")

# ---------- Windows animation effects off: same end states, no frames in between ----------
motion.animations_enabled = lambda: False
pointer(w, w.menu_btn)
assert w.menu_btn.feedback.hover.value == 1 and w.pill.light.value == 1 and not clock.running
pointer_out(w); assert w.menu_btn.feedback.hover.value == 0
w.toggle_settings(); assert w.panel.isVisible() and not clock.running
w.toggle_settings(); assert w.height() == tall and not clock.running
w.set_state("transcribing"); assert w.badge._arc.value == 1 and not clock.running
w.set_state("recording"); w.wave.set_level(0.8); step(20)
assert w.wave.isVisible() and w.wave.heights[4] > 8, "the level is information, it stays live"
w.set_state("idle"); step(2); assert not clock.running and not w.wave.isVisible()
w.set_paused(True); assert w.windowOpacity() == 1 and w.badge._asleep.value == 1 and not clock.running
print("PASS reduced motion")

print("\nALL PASS")

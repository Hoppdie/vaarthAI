"""Home: is it working, how do I use it, what did it just write."""

import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QPlainTextEdit, QVBoxLayout, QWidget

from ..glass import GlassFrame
from ..indicators import Badge, Waveform
from ..history import Entry, is_doubtful
from .buttons import Button, Keycap
from .history_list import clock
from .parts import Buttons, Card, Columns, Glyph, Page, Rule, Text, announce, caption
from .problems import explain, not_typed
from .style import BODY, CAUTION, DANGER, EDGE, GOOD, HEAD, LIVE, TEXT, TEXT_2, TEXT_3, font


class StatusPill(GlassFrame):
    """The pill, enlarged: same badge, waveform, rim and recording glow.

    Reuses the pill's surface class. Outside a GlassHost it has no backdrop to
    sample, so it paints its solid fill; this window never blurs anything.
    """

    pause_toggled = Signal()
    help_requested = Signal()
    retry_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(30, "regular", parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 14, 16, 14)
        row.setSpacing(14)
        self.badge = Badge()
        self.wave = Waveform()
        self.wave.setFixedWidth(96)
        self.wave.hide()
        words = QVBoxLayout()
        words.setSpacing(1)
        self.title = Text("", TEXT, HEAD + 1, QFont.DemiBold)
        self.detail = Text("", TEXT_2, BODY)
        words.addWidget(self.title)
        words.addWidget(self.detail)
        self.button = Button("Pause", "plain", "pause")
        self.button.clicked.connect(self._pressed)
        row.addWidget(self.badge)
        row.addLayout(words, 1)
        row.addWidget(self.wave)
        row.addWidget(self.button)

        self.state, self.key, self.engine_ok = "loading", "Right Ctrl", False
        self.paused = self.latched = False
        self.key_dead = False
        self.problem: tuple[str, str] | None = None
        self.heard_nothing = False
        self.refresh()

    def _pressed(self) -> None:
        if self.engine_ok:
            self.pause_toggled.emit()
        else:  # trying again can't help against a block
            (self.help_requested if self._blocked() else self.retry_requested).emit()

    def _blocked(self) -> bool:
        return self.problem is not None and self.problem[0].startswith("Windows blocked")

    def _words(self) -> tuple[str, str]:
        if self.problem and self.state in ("error", "loading"):
            return self.problem
        if self.state == "loading":
            return ("Loading speech model…",
                    "This can take a minute. If Setup hasn’t downloaded the model yet, that happens now (about 3 GB, once).")
        if self.state == "recording":
            if self.latched:
                return "Recording hands-free", f"Press {self.key} once to stop."
            return "Recording", f"Let go of {self.key} to stop."
        if self.state == "transcribing":
            return "Writing in English…", "Your voice stays on this PC."
        if self.state == "writing":
            return "Writing your prompt…", "Turning what you said into a prompt for your AI tool. Only the text is used."
        if self.key_dead:
            return "Shortcut isn’t working", "Restart VaarthAI to turn the shortcut back on."
        if self.paused:
            return "Dictation is paused", f"{self.key} does nothing until you resume."
        if self.problem:
            return self.problem
        if self.heard_nothing:
            return "No speech heard", "Talk close to the microphone, or choose another one in Settings."
        return "Ready", (f"Hold {self.key} in any app and talk in Tamil, English or both. Let go, and English text "
                         "appears where you’re typing.")

    def refresh(self) -> None:
        title, detail = self._words()
        if title != self.title.text() and self.isVisible():
            announce(self, title)
        self.title.setText(title)
        self.detail.setText(detail)
        failed = self.problem is not None and not self.engine_ok
        self.badge.latched = self.latched
        self.badge.set_state("error" if failed or self.key_dead else "idle" if self.state == "done" else self.state)
        recording = self.state == "recording"
        self.wave.setVisible(recording)
        self.wave.start() if recording else self.wave.stop()
        self.button.setText(("See what you can do" if self._blocked() else "Try again") if failed else "Resume" if self.paused else "Pause")
        self.button.set_icon("" if failed else "play" if self.paused else "pause")
        self.button.setEnabled(self.engine_ok or failed)
        self.button.updateGeometry()
        self.glow = QColor(LIVE)
        self.glow.setAlpha(150 if recording else 0)
        self.update()


class _Step(QWidget):
    """One line of the checklist: ring or tick, words, and optionally something to do."""

    def __init__(self, title: str):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        self.mark = Glyph("todo", EDGE, 20)
        self.words = QVBoxLayout()
        self.words.setSpacing(2)
        self.title = Text(title, TEXT, weight=QFont.Medium)
        self.note = caption("", TEXT_2)
        self.words.addWidget(self.title)
        self.words.addWidget(self.note)
        row.addWidget(self.mark, 0, Qt.AlignTop)
        row.addLayout(self.words, 1)
        self.done = False

    def show_state(self, done: bool, note: str, bad: bool = False) -> None:
        self.done = done
        self.mark.show_as("alert" if bad else "done" if done else "todo", DANGER if bad else GOOD if done else EDGE)
        self.note.setText(note)
        self.setAccessibleName(f"{self.title.text()}: {'done' if done else 'needs attention' if bad else 'to do'}")


class HomePage(Page):
    pause_toggled = Signal()
    help_requested = Signal()
    retry_requested = Signal()
    settings_requested = Signal()
    history_requested = Signal()
    fix_requested = Signal(object)      # Entry
    checklist_hidden = Signal()

    def __init__(self, parent=None):
        super().__init__("Home", parent=parent)
        self.title.hide()  # the status line is the headline here
        self._last: Entry | None = None
        self._microphone = ""

        self.status = StatusPill()
        self.status.pause_toggled.connect(self.pause_toggled)
        self.status.help_requested.connect(self.help_requested)
        self.status.retry_requested.connect(self.retry_requested)
        self.column.addWidget(self.status)
        self.column.addSpacing(2)

        self.cards = Columns()
        self.checklist = self._build_checklist()
        self.how = self._build_how()
        self.cards.left.addWidget(self.checklist)
        self.cards.left.addWidget(self._build_last())
        self.cards.right.addWidget(self.how)
        self.cards.right.addWidget(self._build_facts())
        self.column.addWidget(self.cards)
        self.column.addStretch(1)
        self._copied = QTimer(self, singleShot=True, interval=1600)
        self._copied.timeout.connect(lambda: self._show_copied(False))
        self._refresh_last()

    def show_checklist(self, on: bool) -> None:
        # the instructions fill the gap the checklist leaves, so both columns end level
        self.checklist.setVisible(on)
        for stack in (self.cards.left, self.cards.right):
            stack.removeWidget(self.how)
        self.cards.right.insertWidget(0, self.how) if on else self.cards.left.addWidget(self.how)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        size = BODY + (4.5 if e.size().width() >= 1300 else 1.5)
        if self.last_text.font().pointSizeF() != font(size).pointSizeF():
            self.last_text.setFont(font(size))

    # ---------- cards ----------

    def _build_checklist(self) -> Card:
        card = Card("Get started")
        hide = Button("Hide", "quiet")
        hide.setAccessibleName("Hide the Get started list")
        hide.clicked.connect(self._hide_checklist)
        card.add_action(hide)
        self.step_engine = _Step("Speech model")
        self.step_mic = _Step("Microphone")
        self.step_try = _Step("Try it here")
        self.practice = QPlainTextEdit()
        self.practice.setAccessibleName("Practice box")
        self.practice.setPlaceholderText("Click here, then hold the shortcut and talk")
        self.practice.setFont(font())
        self.practice.setTabChangesFocus(True)
        self.practice.setFixedHeight(round(self.practice.fontMetrics().lineSpacing() * 2) + 22)
        self.step_try.words.addSpacing(6)
        self.step_try.words.addWidget(self.practice)
        for step in (self.step_engine, self.step_mic, self.step_try):
            step.words.addStretch(1)  # spare height goes below the words, not between them
            card.body.addWidget(step)
        self.step_engine.show_state(False, "Loading…")
        self.step_mic.show_state(False, "Looking for one…")
        self._practice_note()
        return card

    def _build_last(self) -> Card:
        card = Card("Last result")
        self.last_when = caption()
        card.head.addWidget(self.last_when)
        self.last_text = Text("", TEXT, BODY + 1.5)
        card.body.addWidget(self.last_text)
        self.last_doubt = caption("VaarthAI isn’t sure about this one. Check it before you send it.", CAUTION)
        card.body.addWidget(self.last_doubt)
        self.copy = Button("Copy text", "plain", "copy")
        self.fix = Button("Correct a word", "plain", "pen")
        self.all = Button("History", "quiet")
        self.all.setAccessibleName("Open History")
        self.copy.clicked.connect(self._copy)
        self.fix.clicked.connect(lambda: self._last and self.fix_requested.emit(self._last))
        self.all.clicked.connect(self.history_requested)
        card.body.addWidget(Buttons(self.copy, self.fix, self.all, last_apart=True))
        return card

    def _build_how(self) -> Card:
        card = Card("How to dictate")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(12)
        grid.setColumnStretch(1, 1)
        self.keys = [Keycap("Right Ctrl") for _ in range(3)]
        taps = QHBoxLayout()
        taps.setSpacing(4)
        taps.addWidget(self.keys[1])
        taps.addWidget(self.keys[2])
        taps.addStretch(1)
        grid.addWidget(self.keys[0], 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        grid.addWidget(Text("Hold it, talk, then let go."), 0, 1)
        grid.addLayout(taps, 1, 0)
        grid.addWidget(Text("Double-tap to talk hands-free. Press it once to stop."), 1, 1)
        card.body.addLayout(grid)
        card.body.addWidget(caption(
            "Talk in Tamil, English or both; the text is always English. VaarthAI can make mistakes, so read the "
            "text before you send it.",
            TEXT_2))
        return card

    def _build_facts(self) -> Card:
        card = Card("On this PC")
        self.engine_fact = self._fact(card, "Speech model")
        self.engine_fact.setText("Loading…")
        self.mic_fact = self._fact(card, "Microphone", "Change")
        self.saving_fact = self._fact(card, "Recordings", "Change")
        return card

    def _fact(self, card: Card, name: str, button: str = "") -> Text:
        card.body.addWidget(Rule())
        row = QHBoxLayout()
        row.setSpacing(12)
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(caption(name))
        value = Text("")
        words.addWidget(value)
        row.addLayout(words, 1)
        if button:
            b = Button(button, "quiet")
            b.setAccessibleName(f"Change {name.lower()} in Settings")
            b.clicked.connect(self.settings_requested)
            row.addWidget(b)
        card.body.addLayout(row)
        return value

    # ---------- data in ----------

    def set_key(self, label: str) -> None:
        self.status.key = label
        self.status.refresh()
        for cap in self.keys:
            cap.set_text(label)
        self._practice_note()

    def set_engine(self, ok: bool, detail: str) -> None:
        self.status.engine_ok = ok
        self.engine_fact.setText(detail)
        self.step_engine.show_state(ok, detail)
        self.status.refresh()

    def set_state(self, state: str) -> None:
        self.status.state = state
        if state in ("loading", "recording", "transcribing", "writing"):
            self.status.problem = None
            self.status.heard_nothing = False
        self.status.refresh()

    def set_problem(self, raw: str) -> None:
        self.status.problem = explain(raw)
        if not self.status.engine_ok:
            title = self.status.problem[0]
            self.engine_fact.setText(title)
            self.step_engine.show_state(False, title + ".", bad=True)
        self.status.refresh()

    def set_undelivered(self, reason: str) -> None:
        self.status.problem = not_typed(reason)
        self.status.refresh()

    def set_microphone(self, name: str, found: bool) -> None:
        self._microphone = name
        self.mic_fact.setText(name)
        self.step_mic.show_state(found, f"Using {name}." if found else name, bad=not found)

    def set_saving(self, on: bool) -> None:
        self.saving_fact.setText("Saved on this PC" if on else "Not saved. Your voice stays on this PC.")

    def set_result(self, entry: Entry | None) -> None:
        """Latest dictation, or None when nothing was heard."""
        self.status.heard_nothing = entry is None
        if entry:
            self._last = entry
            self._refresh_last()
            self.step_try.show_state(True, "It works. Now try it in any other app.")
        self.status.refresh()

    def keep_in_step(self, entries: list[Entry]) -> None:
        """History changed: show a corrected text, drop a deleted one."""
        if self._last:
            self._last = next((e for e in entries if e.id == self._last.id), None)
            self._refresh_last()

    def _refresh_last(self) -> None:
        e = self._last
        for w in (self.copy, self.fix, self.last_when, self.all):
            w.setVisible(e is not None)
        self.last_doubt.setVisible(bool(e and is_doubtful(e.confidence) and not e.fixed))
        if e is None:
            self.last_text.setText("What you dictate appears here.")
            self.last_text.set_color(TEXT_2)
            return
        self.last_text.set_color(TEXT)
        self.last_text.setText(e.text if len(e.text) <= 420 else e.text[:420].rsplit(" ", 1)[0] + "…")
        self.last_when.setText(clock(e.when) if time.time() - e.when < 86400 else "")
        self._show_copied(False)

    # ---------- actions ----------

    def _practice_note(self) -> None:
        if not self.step_try.done:
            self.step_try.show_state(False, f"Click the box, hold {self.status.key}, and say: "
                                            "Naalaikku office-ku varen.")

    def _copy(self) -> None:
        if self._last:
            QGuiApplication.clipboard().setText(self._last.text)
            self._show_copied(True)
            self._copied.start()
            announce(self, "Copied")

    def _show_copied(self, yes: bool) -> None:
        self.copy.setText("Copied" if yes else "Copy text")
        self.copy.set_icon("check" if yes else "copy")
        self.copy.updateGeometry()

    def _hide_checklist(self) -> None:
        self.show_checklist(False)
        self.copy.setFocus(Qt.OtherFocusReason) if self._last else self.status.button.setFocus(Qt.OtherFocusReason)
        self.checklist_hidden.emit()

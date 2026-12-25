"""Settings: everything in the pill's panel, plus the microphone and the data folder."""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .buttons import Button, KeyCapture, Toggle, ToolButton
from .parts import Card, Choice, Columns, Page, Row
from .prompt_card import PromptCard

DEFAULT_MIC = ""  # setting value for "whatever Windows uses"


def _size(n: int) -> str:
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{max(1, round(n / 1e6))} MB"


class SettingsPage(Page):
    capture_started = Signal()
    capture_cancelled = Signal()
    microphone_chosen = Signal(str)       # device name, "" for the Windows default
    microphones_wanted = Signal()         # look for devices again
    autopause_toggled = Signal(bool)
    saving_toggled = Signal(bool)
    pause_toggled = Signal()
    folder_requested = Signal()
    history_requested = Signal()
    quit_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("Settings", parent=parent)
        self._saving = False
        self._stored = (0, 0.0, 0)
        cards = Columns()
        self.column.addWidget(cards)
        self.column.addStretch(1)

        talk = Card("Dictation")
        self.key = KeyCapture()
        self.key.capture_started.connect(self.capture_started)
        self.key.capture_cancelled.connect(self.capture_cancelled)
        talk.add_row(Row("Shortcut", "Hold it to talk, or double-tap to talk hands-free. One key, or a combination such as "
                         "Ctrl+Alt+V.", self.key))
        self.pause = Button("Pause", "plain", "pause")
        self.pause.clicked.connect(self.pause_toggled)
        self.pause_row = Row("Dictation is on", "Pausing turns the shortcut off until you resume.", self.pause)
        talk.add_row(self.pause_row)
        self.autopause = Toggle("Pause in full-screen apps", True)
        self.autopause.toggled.connect(self.autopause_toggled)
        talk.add_row(Row("Pause in full-screen apps", "Stops dictation while a game or video fills the screen.", self.autopause))
        cards.left.addWidget(talk)

        mic = Card("Microphone")
        self.microphone = Choice("Microphone")
        self.microphone.activated.connect(lambda i: self.microphone_chosen.emit(self.microphone.itemData(i)))
        self.again = ToolButton("refresh", "Look for microphones again")
        self.again.clicked.connect(self.microphones_wanted)
        picker = _Pair(self.microphone, self.again)
        mic.body.addWidget(picker)
        self.mic_note = Row("", "Used from your next dictation.")
        self.mic_note.name.hide()
        mic.body.addWidget(self.mic_note)
        cards.left.addWidget(mic)

        self.prompt = PromptCard()  # wired up by prompt_link.py
        cards.left.addWidget(self.prompt)

        data = Card("Recordings and privacy")
        self.saving = Toggle("Save recordings on this PC", False)
        self.saving.toggled.connect(self.saving_toggled)
        data.add_row(Row(
            "Save recordings on this PC",
            "When this is on, VaarthAI keeps the audio and English text of everything you dictate from then on. They can "
            "be used later to teach the speech model your voice. This includes anything private you say aloud, such as a "
            "password. Recordings stay in VaarthAI’s data folder and are never uploaded. You can stop or delete them at "
            "any time.",
            self.saving))
        self.folder = Button("Open folder", "plain", "folder")
        self.folder.clicked.connect(self.folder_requested)
        self.stored_row = Row("No recordings", "", self.folder)
        data.add_row(self.stored_row)
        self.review = Button("Show recordings", "plain")
        self.review.clicked.connect(self.history_requested)
        self.review_row = Row("Review or delete", "Search them, delete one, or delete them all.", self.review)
        data.add_row(self.review_row)
        cards.right.addWidget(data)

        app = Card("VaarthAI")
        self.quit = Button("Quit VaarthAI", "danger")
        self.quit.clicked.connect(self.quit_requested)
        app.add_row(Row("Quit", "Closing this window keeps VaarthAI running in the tray. Quitting stops dictation and "
                        "clears this session’s history.", self.quit))
        cards.right.addWidget(app)

        self.set_microphones([], DEFAULT_MIC, "")
        self._refresh_stored()

    # ---------- data in (none of these emit) ----------

    def set_key(self, label: str) -> None:
        self.key.set_label(label)

    def set_paused(self, paused: bool) -> None:
        self.pause.setText("Resume" if paused else "Pause")
        self.pause.set_icon("play" if paused else "pause")
        self.pause.updateGeometry()
        self.pause_row.name.setText("Dictation is paused" if paused else "Dictation is on")
        self.pause.setAccessibleName(f"{self.pause.text()} dictation")

    def set_autopause(self, on: bool) -> None:
        self.autopause.show_checked(on)

    def set_saving(self, on: bool) -> None:
        self._saving = on
        self.saving.show_checked(on)
        self._refresh_stored()

    def set_stored(self, count: int, hours: float, size: int) -> None:
        self._stored = (count, hours, size)
        self._refresh_stored()

    def _refresh_stored(self) -> None:
        count, hours, size = self._stored
        self.review_row.setVisible(count > 0)
        self.review_row.rule.setVisible(count > 0)
        if count:
            spoken = f"{hours:.1f} hours" if hours >= 1 else f"{max(1, round(hours * 60))} min"
            self.stored_row.name.setText(f"{count:,} recording{'' if count == 1 else 's'}, {_size(size)}")
            self.stored_row.set_note(f"{spoken} of audio." if self._saving else
                                     "New dictation isn’t saved. Earlier recordings are still on this PC.")
        else:
            self.stored_row.name.setText("No recordings")
            self.stored_row.set_note("Your next dictation is the first one saved." if self._saving
                                     else "VaarthAI isn’t saving anything you say.")
        self.folder.setEnabled(count > 0 or self._saving)

    def set_microphones(self, names: list[str], chosen: str, default: str) -> None:
        """chosen is the saved setting. A saved microphone that is unplugged stays listed, marked as missing."""
        self.microphone.clear()
        self.microphone.addItem("Windows default", DEFAULT_MIC)
        for name in names:
            self.microphone.addItem(name, name)
        missing = bool(chosen) and chosen not in names
        if missing:
            self.microphone.addItem(f"{chosen} (not connected)", chosen)
        self.microphone.setCurrentIndex(max(0, self.microphone.findData(chosen)))
        if not names:
            note = "No microphone found. Connect a microphone or headset, then look again."
        elif missing:
            note = "This microphone isn’t connected, so the Windows default is used until it is."
        elif not chosen and default:
            note = f"Right now that is {default}."
        else:
            note = "A change is used from your next dictation."
        self.mic_note.set_note(note)


class _Pair(QWidget):
    """A stretching control with a small button beside it."""

    def __init__(self, main: QWidget, side: QWidget):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(6)
        row.addWidget(main, 1)
        row.addWidget(side, 0, Qt.AlignVCenter)

    def minimumSizeHint(self) -> QSize:
        return QSize(160, 38)

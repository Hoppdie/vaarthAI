"""Settings, Prompt mode: when it is on, and which writer turns speech into a prompt.

Data comes in through show(); every signal is a user's action. Keys are never
shown again once saved: the field only says whether one is stored.
"""

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from .buttons import Button, Toggle
from .parts import Card, Choice, Field, Row

WRITERS = (("local", "Built-in, on this PC"), ("claude", "Claude, with your API key"),
           ("other", "Another service (OpenAI-compatible)"))
NOTES = {
    "local": "Runs on your graphics card, and nothing leaves this PC. Good for everyday requests. Claude writes "
             "clearly better prompts.",
    "claude": "Only the English text of what you said goes to Anthropic, never your voice, and only for "
              "dictations that become prompts. Get a key at console.anthropic.com. Usage is billed to that account.",
    "other": "Only the English text of what you said goes to this address. OpenAI, Gemini, OpenRouter, or Ollama "
             "and LM Studio on this PC (for example http://localhost:11434/v1, with no key).",
}


class _Pair(QWidget):
    def __init__(self, main: QWidget, side: QWidget):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(6)
        row.addWidget(main, 1)
        row.addWidget(side, 0, Qt.AlignVCenter)

    def minimumSizeHint(self) -> QSize:
        return QSize(160, 38)


class PromptCard(Card):
    always_toggled = Signal(bool)
    apps_toggled = Signal(bool)
    apps_changed = Signal(str)
    writer_chosen = Signal(str)
    download_requested = Signal()
    key_saved = Signal(str, str)          # "claude" | "other", the key ("" removes it)
    other_changed = Signal(str, str)      # address, model

    def __init__(self, parent=None):
        super().__init__("Prompt mode", parent)
        self.always = Toggle("Prompt mode", False)
        self.always.toggled.connect(self.always_toggled)
        self.add_row(Row("Prompt mode", "Turns what you say into a clear prompt for an AI coding tool, with the "
                         "technical details it needs. It is typed as one paragraph, because a new line would send "
                         "the message. Copy it from the pill for the version with line breaks.", self.always))
        self.in_apps = Toggle("On by itself in coding apps", True)
        self.in_apps.toggled.connect(self.apps_toggled)
        self.add_row(Row("On by itself in coding apps", "In the apps below, once a writer is set up. Programs "
                         "end in .exe; other words are matched in the window title, such as a ChatGPT tab.",
                         self.in_apps))
        self.apps = Field("Coding apps")
        self.apps.editingFinished.connect(lambda: self.apps_changed.emit(self.apps.text()))
        self.body.addWidget(self.apps)

        self.writer = Choice("Prompt writer")
        for value, label in WRITERS:
            self.writer.addItem(label, value)
        self.writer.activated.connect(lambda i: self.writer_chosen.emit(self.writer.itemData(i)))
        self.writer_row = Row("Writer", NOTES["local"])
        self.add_row(self.writer_row)
        self.body.addWidget(self.writer)

        self.download = Button("Download", "plain")
        self.download.clicked.connect(self.download_requested)
        self.local_row = Row("Built-in writer", "", self.download)
        self.add_row(self.local_row)

        self.key = Field("API key")
        self.key.setEchoMode(QLineEdit.Password)
        self.save_key = Button("Save key", "plain")
        self.save_key.clicked.connect(self._save_key)
        self.key.returnPressed.connect(self._save_key)
        self.key_pair = _Pair(self.key, self.save_key)
        self.body.addWidget(self.key_pair)

        self.url = Field("Service address", "https://api.openai.com/v1")
        self.model = Field("Model name", "for example the model's name from the service's list")
        for f in (self.url, self.model):
            f.editingFinished.connect(lambda: self.other_changed.emit(self.url.text().strip(), self.model.text().strip()))
            self.body.addWidget(f)
        self.status = Row("", "")
        self.status.name.hide()
        self.body.addWidget(self.status)
        self._writer = "local"

    def _save_key(self) -> None:
        self.key_saved.emit(self._writer, self.key.text())
        self.key.clear()

    # ---------- data in (none of these emit) ----------

    def set_state(self, *, always: bool, in_apps: bool, apps: str, writer: str, local_ready: bool,
             key_stored: bool, url: str, model: str, problem: str, downloading: bool = False) -> None:
        self._writer = writer
        self.always.show_checked(always)
        self.in_apps.show_checked(in_apps)
        if not self.apps.hasFocus():
            self.apps.setText(apps)
        self.apps.setEnabled(in_apps)
        self.writer.setCurrentIndex(max(0, self.writer.findData(writer)))
        self.writer_row.set_note(NOTES[writer])

        local = writer == "local"
        self.local_row.setVisible(local)
        self.local_row.rule.setVisible(local)
        self.download.setVisible(not local_ready)
        self.download.setEnabled(not downloading)
        self.download.setText("Downloading…" if downloading else "Download")
        self.local_row.name.setText("Downloaded" if local_ready else "Not downloaded yet")
        self.local_row.set_note("" if local_ready else "About 3.1 GB, once. Interrupted? Click it again to continue.")

        self.key_pair.setVisible(not local)
        self.key.setPlaceholderText("A key is saved. Type a new one to replace it, or save it empty to remove it"
                                    if key_stored else ("sk-ant-…" if writer == "claude" else "Key, if the service needs one"))
        for f, value in ((self.url, url), (self.model, model)):
            f.setVisible(writer == "other")
            if not f.hasFocus():
                f.setText(value)
        self.status.set_note(problem or ("Ready. Dictations become prompts when prompt mode is on, or in the apps "
                                         "above." if in_apps else "Ready. Turn prompt mode on to use it."))

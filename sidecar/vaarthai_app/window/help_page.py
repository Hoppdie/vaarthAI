"""Help and feedback: report a problem, shortcuts, known limits, version, licence."""

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout

from .. import __version__
from .buttons import Button, Keycap
from .links import LICENCE_URL, SOURCE_URL, can_report
from .parts import Buttons, Card, Columns, Page, Rule, Text, announce, caption
from .style import TEXT, TEXT_2, TEXT_3

_DICTATE = "dictate"  # stands for the current dictation key

_KEYS = (
    ("Dictating, in any app", (
        ((_DICTATE,), "Hold to talk"),
        ((_DICTATE, _DICTATE), "Talk hands-free. Press once to stop"),
    )),
    ("In this window", (
        (("Ctrl", "1"), "Home. 2 to 5 open the other sections"),
        (("Ctrl", "F"), "Search History, or Dictionary while it is open"),
        (("F11",), "Fill the screen, or go back to the smaller window"),
        (("Ctrl", "W"), "Show only the floating bar"),
    )),
    ("In the History list", (
        (("Enter",), "Copy text"),
        (("F2",), "Correct a word"),
        (("Delete",), "Delete"),
    )),
)

_LIMITS = (
    ("Smart App Control", "On some Windows 11 PCs it blocks PyTorch, which runs the speech model. It can’t make an "
                          "exception for one app. The safest choice is to wait for a version of VaarthAI built on signed "
                          "components, or use another PC. Turning it off lowers protection for the whole PC."),
    ("Apps run as administrator", "Windows won’t let VaarthAI type in them. Copy the text from Home instead."),
    ("Games", "Some games don’t accept dictated text."),
    ("Long dictations", "Speech over 30 seconds is written in parts, and a phrase is sometimes repeated."),
    ("Always English", "Tamil speech is translated. VaarthAI doesn’t write Tamil text."),
    ("Graphics card", "Without an NVIDIA card with about 4 GB free, each sentence can take much longer to appear."),
)


class HelpPage(Page):
    report_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("Help and feedback", parent=parent)
        self._key = "Right Ctrl"
        self._caps: list[Keycap] = []
        cards = Columns()
        cards.left.addWidget(self._build_report())
        cards.left.addWidget(self._build_keys())
        cards.right.addWidget(self._build_limits())
        cards.right.addWidget(self._build_about())
        self.column.addWidget(cards)
        self.column.addStretch(1)
        self._settle = QTimer(self, singleShot=True, interval=1600)
        self._settle.timeout.connect(lambda: self._show_copied(False))

    # ---------- cards ----------

    def _build_report(self) -> Card:
        card = Card("Something not working?")
        self.report = Button("Report a problem", "primary")
        self.report.setAccessibleDescription("Shows what will be sent before anything opens")
        self.report.clicked.connect(self.report_requested)
        self.copy = Button("Copy technical details", "plain", "copy")
        self.copy.clicked.connect(self._copy)
        self.idea = Text("Tell us what went wrong. You see the details before anything is sent, and your recordings "
                         "aren’t attached.", TEXT_2)
        card.body.addWidget(self.idea)
        card.body.addWidget(Buttons(self.report, self.copy))
        card.body.addWidget(caption("The technical details are only these lines. They don’t include what you said."))
        self.details = caption("", TEXT_2)
        self.details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        card.body.addWidget(self.details)
        if not can_report():  # no form yet: do not offer something that cannot work
            self.report.hide()
            self.idea.setText("Restart VaarthAI first. If the problem stays, copy these details for whoever helps you.")
        return card

    def _build_keys(self) -> Card:
        card = Card("Keyboard shortcuts")
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        line = 0
        for group, keys in _KEYS:
            if line:
                grid.setRowMinimumHeight(line, 6)
                line += 1
            grid.addWidget(caption(group), line, 0, 1, 2)
            line += 1
            for combo, does in keys:
                caps = QHBoxLayout()
                caps.setSpacing(4)
                for k in combo:
                    cap = Keycap(self._key if k == _DICTATE else k)
                    if k == _DICTATE:
                        self._caps.append(cap)
                    caps.addWidget(cap)
                caps.addStretch(1)
                grid.addLayout(caps, line, 0)
                grid.addWidget(Text(does), line, 1)
                line += 1
        card.body.addLayout(grid)
        self.clash = caption("Your shortcut is Right Ctrl, so use the left Ctrl key for these.")
        card.body.addWidget(self.clash)
        return card

    def _build_limits(self) -> Card:
        card = Card("What VaarthAI can’t do")
        for name, what in _LIMITS:
            card.body.addWidget(Rule())
            pair = QVBoxLayout()
            pair.setSpacing(2)
            pair.addWidget(Text(name, TEXT, weight=QFont.Medium))
            pair.addWidget(caption(what, TEXT_2))
            card.body.addLayout(pair)
        return card

    def _build_about(self) -> Card:
        card = Card("About")
        card.body.addWidget(Text(f"VaarthAI {__version__}", TEXT, weight=QFont.Medium))
        card.body.addWidget(Text(
            "From வார்த்தை (vaarthai), Tamil for “word”. Free and open source under the MIT licence. "
            "Speech model: Whisper by OpenAI. Built-in prompt writer: Qwen2.5 by Alibaba Cloud. Both open "
            "source.", TEXT_2))
        card.body.addWidget(caption("An independent project, not affiliated with OpenAI.", TEXT_3))
        links = []
        for label, url in (("View the source code", SOURCE_URL), ("Licence", LICENCE_URL)):
            b = Button(label, "plain", "outward")
            b.setAccessibleDescription("Opens in your browser")
            b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            links.append(b)
        card.body.addWidget(Buttons(*links))
        return card

    # ---------- data in ----------

    def set_key(self, label: str) -> None:
        self._key = label
        for cap in self._caps:
            cap.set_text(label)
        self.clash.setVisible(label == "Right Ctrl")

    def set_details(self, details: str) -> None:
        """Exactly the lines a report would carry (diagnostics.build_details)."""
        self.details.setText(details)

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.details.text())
        self._show_copied(True)
        self._settle.start()
        announce(self, "Copied")

    def _show_copied(self, yes: bool) -> None:
        self.copy.setText("Copied" if yes else "Copy technical details")
        self.copy.set_icon("check" if yes else "copy")

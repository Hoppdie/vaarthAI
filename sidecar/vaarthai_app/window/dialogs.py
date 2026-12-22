"""Dialogs of the full window: correct a result, confirm a deletion, report a problem.

FixDialog feeds the same Teach logic as the pill's pen (Controller.teach). It
starts from the whole sentence, and says before saving what will be learned.
"""

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication, QTextCursor
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPlainTextEdit, QVBoxLayout

from ..library import Library
from .buttons import Button, TickBox
from .parts import Rule, Text, announce, caption
from .style import BODY, HEAD, SMALL, TEXT, TEXT_2, dark_title_bar, font, stylesheet

class _Sheet(QDialog):
    """Modal to the window that opened it. Deleted on close, so no dictated text lingers in it."""

    def __init__(self, title: str, parent):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModal)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setStyleSheet(stylesheet())
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(24, 20, 24, 20)
        self.box.setSpacing(10)
        self.box.addWidget(Text(title, TEXT, HEAD + 2, QFont.DemiBold))
        if parent is None:  # opened from the pill: its own window, above the app being typed into
            self.setWindowFlag(Qt.WindowStaysOnTopHint)
        self.setFixedWidth(500 if parent is None else min(500, parent.width() - 60))
        dark_title_bar(int(self.winId()))

    def add_buttons(self, *buttons: Button) -> None:
        self.box.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        for b in buttons:
            row.addWidget(b)
        self.box.addLayout(row)

    def open(self) -> None:
        # Wrapped labels only know their height at a given width
        self.setFixedHeight(self.box.totalHeightForWidth(self.width()))
        super().open()
        if self.parent() is None:
            self.raise_()
            self.activateWindow()


class ConfirmDialog(_Sheet):
    """Names what will be lost. The safe choice has the focus."""

    def __init__(self, parent, title: str, detail: str, action: str):
        super().__init__(title, parent)
        self.box.addWidget(Text(detail, TEXT_2))
        cancel, do = Button("Cancel"), Button(action, "danger")
        cancel.clicked.connect(self.reject)
        do.clicked.connect(self.accept)
        self.add_buttons(cancel, do)
        cancel.setFocus(Qt.TabFocusReason)


class ReportDialog(_Sheet):
    """Shows exactly what a report carries, before any browser opens.

    A prefilled link hands its answers to Google when the page loads, submitted
    or not, so the choice has to be made here and not on the form.
    """

    def __init__(self, parent, details: str, with_details: str, without: str, github: str):
        super().__init__("Report a problem", parent)
        self.box.addWidget(caption("சிக்கலைத் தெரிவிக்க"))
        self.box.addWidget(Text("This opens a Google form in your browser with the details below. Google, or GitHub "
                                "if you choose that, receives them and the kind of problem as soon as the page opens.", TEXT_2))
        self.details = QPlainTextEdit(details)
        self.details.setReadOnly(True)
        self.details.setTabChangesFocus(True)
        self.details.setAccessibleName("Details in the report")
        self.details.setFont(font(SMALL))
        self.details.setFixedHeight(self.details.fontMetrics().lineSpacing() * 8 + 24)
        self.box.addWidget(self.details)
        self.box.addWidget(caption("VaarthAI leaves out your voice, your words, file locations and your Windows name.\n"
                                   "உங்கள் குரலோ, நீங்கள் பேசியதோ அனுப்பப்படாது.", TEXT_2))
        public = Button("Use GitHub instead (public)", "quiet", "outward")
        public.clicked.connect(lambda: self._go(github))
        copy = Button("Copy details", "quiet", "copy")
        copy.clicked.connect(self._copy)
        extra = QHBoxLayout()
        extra.addWidget(copy)
        extra.addWidget(public)
        extra.addStretch(1)
        self.box.addLayout(extra)
        cancel, bare, full = Button("Cancel"), Button("Open without details"), Button("Open form", "primary")
        cancel.clicked.connect(self.reject)
        bare.clicked.connect(lambda: self._go(without))
        full.clicked.connect(lambda: self._go(with_details))
        self.add_buttons(cancel, bare, full)
        cancel.setFocus(Qt.TabFocusReason)

    def _go(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url, QUrl.ParsingMode.StrictMode))
        self.accept()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.details.toPlainText())
        announce(self, "Copied")


class _Sentence(QPlainTextEdit):
    """Wraps like a text box, but Enter saves, as in the pill's Teach box."""

    entered = Signal()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.entered.emit()
        else:
            super().keyPressEvent(e)


class FixDialog(_Sheet):
    submitted = Signal(str, str, str, bool)  # entry id, what was typed, corrected, learn the word

    def __init__(self, parent, entry_id: str, typed: str, saved: bool):
        super().__init__("Correct a word", parent)
        self._id, self._typed, self._saved = entry_id, typed, saved
        self.box.addWidget(caption("Change the wrong word below. Text already typed doesn’t change."))

        self.editor = _Sentence(typed)
        self.editor.setAccessibleName("Corrected text")
        self.editor.setFont(font(BODY + 1))
        self.editor.setTabChangesFocus(True)
        lines = min(6, 2 + len(typed) // 52)
        self.editor.setFixedHeight(round(self.editor.fontMetrics().lineSpacing() * 1.15 * lines) + 24)
        self.box.addWidget(self.editor)

        self.learn = TickBox()
        self.learn.setChecked(True)
        keep = self.learn.sizePolicy()
        keep.setRetainSizeWhenHidden(True)  # the buttons must not move while someone types
        self.learn.setSizePolicy(keep)
        self.learn.toggled.connect(self._refresh)
        self.box.addWidget(self.learn)
        self.outcome = caption("", TEXT_2)
        self.outcome.setMinimumHeight(self.outcome.fontMetrics().lineSpacing() * 2 + 4)
        self.outcome.setAlignment(Qt.AlignTop)
        self.box.addWidget(self.outcome)

        self.box.addWidget(Rule())
        cancel, self.save = Button("Cancel"), Button("Save", "primary")
        cancel.clicked.connect(self.reject)
        self.save.clicked.connect(self._submit)
        self.add_buttons(cancel, self.save)
        self.editor.entered.connect(self._submit)
        self.editor.textChanged.connect(self._refresh)
        # not selectAll(): typing just the right word would replace the whole sentence
        self.editor.moveCursor(QTextCursor.End)
        self.editor.setFocus()
        self._refresh()

    def _corrected(self) -> str:
        return " ".join(self.editor.toPlainText().split())

    def _refresh(self) -> None:
        now = self._corrected()
        changed = bool(now) and now != self._typed.strip()
        pair = Library.rule_from(self._typed, now) if changed else None
        lone = changed and _lost_sentence(self._typed, now)
        self.save.setEnabled(changed and not lone)
        self.learn.setVisible(pair is not None)
        kept = "The corrected text is kept with its recording." if self._saved else ""
        if lone:
            note = "Keep the rest of the sentence, and change only the wrong word in it."
        elif pair:
            self.learn.setText(f"From now on, use “{_short(pair[1])}” instead of “{_short(pair[0])}”")
            if self.learn.isChecked():
                note = "Untick this if the word is right in other sentences. You can remove it in Dictionary."
            else:
                note = "No word is learned. " + (kept or "Only the text in History changes.")
        elif changed:
            note = "Only this text changes. VaarthAI learns a word when you swap one slang word or name. " + (
                kept)
        else:
            note = "Change one word or short phrase, and VaarthAI can use it from now on."
        self.outcome.setText(note)
        self.outcome.setAccessibleName(note)

    def _submit(self) -> None:
        if self.save.isEnabled():
            learn = not self.learn.isHidden() and self.learn.isChecked()
            self.submitted.emit(self._id, self._typed, self._corrected(), learn)
            self.accept()


def _lost_sentence(typed: str, now: str) -> bool:
    """A long sentence replaced by a word or two it didn't contain: someone typed
    only the right word. Shortening a sentence keeps some of its own words."""
    before, after = typed.lower().split(), now.lower().split()
    return len(before) >= 4 and len(after) * 3 <= len(before) and not set(before) & set(after)


def _short(words: str) -> str:
    return words if len(words) <= 22 else words[:21] + "…"

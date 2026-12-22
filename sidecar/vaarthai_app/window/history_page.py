"""History: what was dictated, and exactly where it is kept.

Two views that are never mixed. "This session" is the in-memory list, always
there and gone on quit. "Saved on this PC" is the data folder, filled only while
the user has saving switched on. Looking at either one never writes anything.
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QStackedLayout, QVBoxLayout, QWidget

from ..history import Entry
from .buttons import Button, Segmented
from .dialogs import ConfirmDialog
from .history_list import HistoryList
from .parts import Glyph, Notice, Page, SearchField, Text, announce
from .style import HEAD, TEXT, TEXT_2, TEXT_3


def counted(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


class HistoryPage(Page):
    fix_requested = Signal(object)             # Entry
    delete_requested = Signal(list)            # entry ids
    clear_requested = Signal(str)              # "session" | "saved"
    saved_search_requested = Signal(str)       # answer with set_saved()
    saving_options_requested = Signal()
    copied = Signal()

    def __init__(self, parent=None):
        super().__init__("History", fill=True, parent=parent)
        self._session: list[Entry] = []
        self._saved: list[Entry] = []
        self._saved_total = 0
        self._matches = 0
        self._saving = False

        self.scope = Segmented("Which dictations to show", [("session", "This session"), ("saved", "Saved on this PC")])
        self.scope.changed.connect(self._on_scope)
        self.head.addWidget(self.scope)

        self.notice = Notice()
        self.notice.action.connect(self.saving_options_requested)
        self.column.addWidget(self.notice)

        tools = QHBoxLayout()
        tools.setSpacing(10)
        self.search = SearchField("Search history")
        self.search.textChanged.connect(self._on_search)
        self.clear_button = Button("Clear history…", "plain", "trash")
        self.clear_button.clicked.connect(self._confirm_clear)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.clear_button)
        self.column.addLayout(tools)

        # searching the saved ones means asking the database: wait for a pause in typing
        self._ask = QTimer(self, singleShot=True, interval=180)
        self._ask.timeout.connect(lambda: self.saved_search_requested.emit(self.search.text().strip()))

        self.list = HistoryList()
        self.list.action.connect(self._on_action)
        self.empty = _Empty()
        self.empty.button.clicked.connect(self.saving_options_requested)
        self.stack = QStackedLayout()
        self.stack.addWidget(self.list)
        self.stack.addWidget(self.empty)
        self.column.addLayout(self.stack, 1)
        self.column.setSpacing(12)
        self._refresh()

    # ---------- data in ----------

    def set_session(self, entries: list[Entry]) -> None:
        self._session = list(entries)
        self._refresh()

    def set_saved(self, entries: list[Entry], matches: int, total: int) -> None:
        """entries may be only the newest of `matches`; `total` ignores the search."""
        self._saved, self._matches, self._saved_total = list(entries), matches, total
        self._refresh()

    def set_saving(self, on: bool) -> None:
        self._saving = on
        self._refresh()

    def first_focus(self) -> QWidget:
        return self.search

    # ---------- view ----------

    def _refresh(self) -> None:
        query = self.search.text().strip()
        saved_view = self.scope.current() == "saved"
        self.scope.set_label("session", f"This session  {len(self._session)}")
        self.scope.set_label("saved", f"Saved on this PC  {self._saved_total:,}")

        if saved_view:
            shown = self._saved
            pool = self._saved_total
        else:
            words = query.casefold()
            shown = [e for e in self._session if words in e.text.casefold()]
            pool = len(self._session)
        self.clear_button.setText("Delete all recordings…" if saved_view else "Clear history…")
        self.clear_button.updateGeometry()
        self.search.setEnabled(pool > 0 or bool(query))
        self.clear_button.setEnabled(pool > 0)
        self.list.rows.mark_saved = not saved_view
        self.list.show_entries(shown)
        self.stack.setCurrentWidget(self.list if shown else self.empty)
        self._explain(saved_view, query)
        self.notice.setVisible(not saved_view or pool > 0)  # otherwise the empty page says the same
        if not shown:
            self.empty.show_text(*self._why_empty(saved_view, query, pool))

    def _explain(self, saved_view: bool, query: str) -> None:
        if saved_view:
            state = "on" if self._saving else "off, so nothing new is added"
            more = ""
            if self._matches > len(self._saved):
                more = f" Newest {len(self._saved)} shown; search finds older ones."
            self.notice.show_text(f"Recordings and their text, on this PC only. Saving is {state}.{more}",
                                  "good" if self._saving else "quiet", "Recording settings")
        elif self._saving:
            self.notice.show_text("This list is gone when you quit. Saving is on, so each recording and its text also stay on this PC.",
                                  "good", "Recording settings")
        else:
            self.notice.show_text("This list is only for this session. It is never written to disk, and it is gone when you quit VaarthAI.",
                                  "quiet", "Recording settings")

    def _why_empty(self, saved_view: bool, query: str, pool: int) -> tuple[str, str, bool]:
        if query and pool:
            return f"No results for “{query}”", "Check the spelling or try another word.", False
        if saved_view:
            if self._saving:
                return "No recordings yet", "What you dictate from now on is saved and listed here.", False
            return ("Recordings are off", "VaarthAI isn’t saving anything you say. To keep a list after you quit, turn on "
                    "recordings in Settings.", True)
        return "Nothing here yet", "What you dictate is listed here until you quit VaarthAI.", False

    def _on_scope(self, key: str) -> None:
        if key == "saved":
            self.saved_search_requested.emit(self.search.text().strip())
        self._refresh()

    def _on_search(self) -> None:
        if self.scope.current() == "saved":
            self._ask.start()
        else:
            self._refresh()

    # ---------- actions ----------

    def _on_action(self, what: str, entry: Entry) -> None:
        if what == "copy":
            QGuiApplication.clipboard().setText(entry.text)
            self.list.show_copied(entry.id)
            announce(self, "Copied")
            self.copied.emit()
        elif what == "fix":
            self.fix_requested.emit(entry)
        elif entry.saved:
            ask = ConfirmDialog(self.window(), "Delete this recording?",
                                "This removes the audio and text from this PC, also from any training list you exported here. You can’t undo this.", "Delete")
            ask.accepted.connect(lambda: self.delete_requested.emit([entry.id]))
            ask.open()
        else:
            self.delete_requested.emit([entry.id])

    def _confirm_clear(self) -> None:
        scope = self.scope.current()
        if scope == "saved":
            title = f"Delete {counted(self._saved_total, 'recording', 'recordings')}?"
            detail = ("This removes the audio and text from this PC, with your corrections and any training list made "
                      "from them. You can’t undo this.")
            if self._saving:
                detail += " New dictation is still saved."
        else:
            kept = sum(e.saved for e in self._session)
            title = f"Clear {counted(len(self._session), 'item', 'items')}?"
            detail = "This removes the text of this session. You can’t undo this."
            if kept:
                detail = (f"{counted(kept, 'of them is', 'of them are')} also saved on this PC. The recording and its "
                          "text are deleted too. You can’t undo this.")
        ask = ConfirmDialog(self.window(), title, detail, "Clear history" if scope == "session" else "Delete recordings")
        ask.accepted.connect(lambda: self.clear_requested.emit(scope))
        ask.open()


class _Empty(QWidget):
    def __init__(self):
        super().__init__()
        v = QVBoxLayout(self)
        v.setSpacing(6)
        v.addStretch(2)
        v.addWidget(Glyph("history", TEXT_3, 30), 0, Qt.AlignHCenter)
        self.title = Text("", TEXT, HEAD, QFont.DemiBold)
        self.detail = Text("", TEXT_2)
        self.button = Button("Recording settings")
        for w in (self.title, self.detail):
            w.setAlignment(Qt.AlignHCenter)
            w.setMaximumWidth(440)
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(w, 8)
            row.addStretch(1)
            v.addLayout(row)
        v.addSpacing(6)
        v.addWidget(self.button, 0, Qt.AlignHCenter)
        v.addStretch(3)

    def show_text(self, title: str, detail: str, offer: bool) -> None:
        self.title.setText(title)
        self.detail.setText(detail)
        self.button.setVisible(offer)

"""FullWindow: the pill's full view.

Unlike the pill it takes focus, has a taskbar button, can be maximised and
shows up in screenshots. It owns no data and never touches the engine, the
settings file, the glossary or the data folder: everything it wants done leaves
as a signal, everything it shows arrives through a method.
"""

from PySide6.QtCore import QByteArray, QRect, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QWidget

from ..history import Entry
from .dialogs import FixDialog, ReportDialog
from .dictionary_page import DictionaryPage
from .help_page import HelpPage
from .history_page import HistoryPage
from .home_page import HomePage
from .parts import Toast, announce
from .problems import explain
from .settings_page import SettingsPage
from .sidebar import KEYS, SECTIONS, Sidebar
from .style import BG, COMPACT_BELOW, SIDEBAR_NARROW, SIDEBAR_WIDE, dark_title_bar, stylesheet

_MODELS = {"large-v3": "Whisper large-v3", "large-v3-turbo": "Whisper large-v3 turbo",
           "medium": "Whisper medium", "small": "Whisper small"}


class FullWindow(QWidget):
    # ---------- out: the same names as the pill where it has them ----------
    pause_toggled = Signal()
    bind_requested = Signal()
    bind_cancelled = Signal()
    autopause_toggled = Signal(bool)
    logging_toggled = Signal(bool)
    quit_requested = Signal()
    microphone_chosen = Signal(str)                  # device name, "" = Windows default
    microphones_wanted = Signal()                    # look again; answer with set_microphones
    fix_submitted = Signal(str, str, str, bool)      # entry id, typed text, corrected text, learn the word
    history_delete_requested = Signal(list)          # entry ids
    history_clear_requested = Signal(str)            # "session" | "saved"
    saved_history_requested = Signal(str)            # search words; answer with set_saved_history
    word_saved = Signal(str, str, str)               # word it replaces ("" if new), heard, meaning
    word_removed = Signal(str)
    builtin_switched = Signal(str, bool)
    open_requested = Signal(str)                     # "data" folder | "words" file
    checklist_hidden = Signal()
    retry_requested = Signal()                       # load the speech model again
    report_requested = Signal()                      # answer with show_report
    geometry_changed = Signal(str)                   # for settings; give it back to restore_place

    def __init__(self):
        super().__init__(None, Qt.Window)
        self.setMinimumSize(720, 480)
        self.resize(1100, 720)
        self.setStyleSheet(stylesheet())
        self._placed = False
        self._state, self._paused = "loading", False

        self.sidebar = Sidebar()
        self.pages = QStackedWidget()
        self.home, self.history, self.dictionary = HomePage(), HistoryPage(), DictionaryPage()
        self.settings, self.help = SettingsPage(), HelpPage()
        for page in (self.home, self.history, self.dictionary, self.settings, self.help):
            self.pages.addWidget(page)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.sidebar)
        row.addWidget(self.pages, 1)
        self.toast = Toast(self.pages)

        self.sections = self.sidebar.sections
        self.sections.scroller = lambda: self.pages.currentWidget().scroller
        self.sections.currentChanged.connect(self.pages.setCurrentIndex)
        self.sections.currentChanged.connect(self._retitle)
        self.sidebar.collapse.clicked.connect(self.close)
        self._retitle()
        self._wire()
        self._shortcuts()

    def _wire(self) -> None:
        home, history, words, settings = self.home, self.history, self.dictionary, self.settings
        for source, out in (
            (home.pause_toggled, self.pause_toggled), (settings.pause_toggled, self.pause_toggled),
            (home.checklist_hidden, self.checklist_hidden), (self.help.report_requested, self.report_requested),
            (settings.capture_started, self.bind_requested), (settings.capture_cancelled, self.bind_cancelled),
            (settings.microphone_chosen, self.microphone_chosen),
            (settings.microphones_wanted, self.microphones_wanted),
            (settings.autopause_toggled, self.autopause_toggled), (settings.saving_toggled, self.logging_toggled),
            (settings.quit_requested, self.quit_requested),
            (history.delete_requested, self.history_delete_requested),
            (history.clear_requested, self.history_clear_requested),
            (history.saved_search_requested, self.saved_history_requested),
            (words.word_saved, self.word_saved), (words.word_removed, self.word_removed),
            (words.builtin_switched, self.builtin_switched),
        ):
            source.connect(out)
        settings.folder_requested.connect(lambda: self.open_requested.emit("data"))
        words.file_requested.connect(lambda: self.open_requested.emit("words"))
        words.message.connect(self.toast.show_message)
        home.fix_requested.connect(self._fix)
        history.fix_requested.connect(self._fix)
        home.retry_requested.connect(self.retry_requested)
        home.help_requested.connect(lambda: self.go("help"))
        home.history_requested.connect(lambda: self._show_history("session"))
        home.settings_requested.connect(lambda: self.go("settings"))
        history.saving_options_requested.connect(lambda: self.go("settings"))
        settings.history_requested.connect(lambda: self._show_history("saved"))

    def _shortcuts(self) -> None:
        for i, key in enumerate(KEYS):
            QShortcut(QKeySequence(f"Ctrl+{i + 1}"), self, lambda k=key: self.go(k))
        QShortcut(QKeySequence("F1"), self, lambda: self.go("help"))
        QShortcut(QKeySequence("F11"), self, self._toggle_maximised)
        QShortcut(QKeySequence("Ctrl+W"), self, self.close)
        QShortcut(QKeySequence("Ctrl+F"), self, self._find)
        QShortcut(QKeySequence("Ctrl+Z"), self, self.toast.undo)

    # ---------- in: opening ----------

    def open(self, section: str = "", near: QRect | None = None) -> None:
        """Show the window in front. `near` picks the screen the first time, e.g. the pill's rectangle."""
        if not self._placed:
            self._place(near)
        if section:
            self.go(section)
        self.saved_history_requested.emit(self.history.search.text().strip())
        if self.isMinimized():
            self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self.sections.setFocus(Qt.ActiveWindowFocusReason)

    def go(self, section: str) -> None:
        self.sections.setCurrentIndex(KEYS.index(section))

    def restore_place(self, saved: str) -> None:
        """Position, size and maximised state from geometry_changed. Qt keeps it on a connected screen."""
        self._placed = bool(saved) and self.restoreGeometry(QByteArray.fromBase64(saved.encode("ascii", "ignore")))

    def _place(self, near: QRect | None) -> None:
        self._placed = True
        screen = (QGuiApplication.screenAt(near.center()) if near else None) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        size = QSize(1100, 720).boundedTo(area.size() - QSize(40, 60)).expandedTo(self.minimumSize())
        spot = QRect(area.topLeft(), size)
        spot.moveCenter(area.center())
        self.setGeometry(spot)

    # ---------- in: what is going on ----------

    def set_engine_ready(self, model: str, device: str) -> None:
        name = _MODELS.get(model, model)
        where = "on the graphics card" if device == "cuda" else "without a graphics card, so it runs slowly"
        self.home.set_engine(True, f"{name}, {where}")

    def set_state(self, state: str) -> None:
        self._state = state
        self.home.set_state(state)
        self._refresh_status()

    def set_level(self, level: float) -> None:
        self.home.status.wave.set_level(level)

    def set_latched(self, on: bool) -> None:
        self.home.status.latched = on
        self.home.status.refresh()

    def set_paused(self, paused: bool) -> None:
        self._paused = paused
        self.home.status.paused = paused
        self.home.status.refresh()
        self.settings.set_paused(paused)
        self._refresh_status()

    def show_result(self, entry: Entry | None) -> None:
        """The newest dictation, or None if nothing was heard."""
        self.home.set_result(entry)

    def show_undelivered(self, _entry: Entry, reason: str) -> None:
        """Written but not typed. The text itself has already arrived through show_result."""
        self.home.set_undelivered(reason)

    def show_error(self, raw: str) -> None:
        if raw.startswith("couldn't"):  # a word or a setting, not the dictation itself
            title, advice = explain(raw)
            self.toast.show_message(f"{title}. {advice}")
        else:
            self.home.set_problem(raw)

    def set_hotkey_error(self, _raw: str) -> None:
        self.home.status.key_dead = True
        self.home.status.refresh()

    def set_details(self, details: str) -> None:
        self.help.set_details(details)

    def show_report(self, details: str, with_details: str, without: str, github: str) -> None:
        """What a report would carry, then a choice. The three links open only from its buttons."""
        ReportDialog(self, details, with_details, without, github).open()

    def show_note(self, message: str) -> None:
        self.toast.show_message(message)

    # ---------- in: settings ----------

    def set_hotkey_label(self, label: str) -> None:
        for page in (self.home, self.settings, self.help):
            page.set_key(label)

    def set_autopause(self, on: bool) -> None:
        self.settings.set_autopause(on)

    def set_saving(self, on: bool) -> None:
        for page in (self.home, self.history, self.settings):
            page.set_saving(on)

    def set_microphones(self, names: list[str], chosen: str = "", default: str = "") -> None:
        self.settings.set_microphones(names, chosen, default)
        in_use = chosen if chosen in names else default or (names[0] if names else "")
        self.home.set_microphone(in_use or "No microphone found", bool(in_use))

    def show_checklist(self, on: bool) -> None:
        self.home.show_checklist(on)

    # ---------- in: history and words ----------

    def set_session_history(self, entries: list[Entry]) -> None:
        self.history.set_session(entries)
        self.home.keep_in_step(entries)

    def set_saved_history(self, entries: list[Entry], matches: int, total: int) -> None:
        self.history.set_saved(entries, matches, total)

    def set_storage(self, count: int, hours: float, size_bytes: int) -> None:
        self.settings.set_stored(count, hours, size_bytes)

    def set_dictionary(self, user: dict[str, str], builtin: dict[str, str]) -> None:
        self.dictionary.set_words(user, builtin)

    def set_dictionary_problem(self, message: str) -> None:
        self.dictionary.set_problem(message)

    # ---------- inside ----------

    def _fix(self, entry: Entry) -> None:
        dialog = FixDialog(self, entry.id, entry.text, entry.saved)
        dialog.submitted.connect(self.fix_submitted)
        dialog.open()

    def _retitle(self, *_ignored) -> None:
        self.setWindowTitle(f"{SECTIONS[self.sections.currentIndex()][1]} - VaarthAI")

    def _show_history(self, scope: str) -> None:
        self.go("history")
        self.history.scope.select(scope)

    def _find(self) -> None:
        if self.pages.currentWidget().first_focus() is None:
            self.go("history")
        field = self.pages.currentWidget().first_focus()
        field.setFocus(Qt.ShortcutFocusReason)
        field.selectAll()

    def _toggle_maximised(self) -> None:
        self.showNormal() if self.isMaximized() else self.showMaximized()
        announce(self, "Maximised" if self.isMaximized() else "Restored")

    def _refresh_status(self) -> None:
        self.sidebar.show_status(self._state, self._paused)

    def showEvent(self, e):
        super().showEvent(e)
        dark_title_bar(int(self.winId()))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.sidebar.setFixedWidth(SIDEBAR_NARROW if self.width() < COMPACT_BELOW else SIDEBAR_WIDE)
        if self.toast.isVisible():
            self.toast.place()

    def closeEvent(self, e):
        # closing only hides it: dictation goes on, and the tray or the pill opens it again
        self.geometry_changed.emit(bytes(self.saveGeometry().toBase64()).decode("ascii"))
        super().closeEvent(e)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), BG)

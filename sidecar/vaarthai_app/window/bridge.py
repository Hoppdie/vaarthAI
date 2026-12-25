"""Joins the full window to the controller, the key hook and the pill.

The only file here that knows about both sides. Methods, not lambdas: several
controller signals fire on worker threads, and Qt moves the call onto the UI
thread only when the receiver is a method of a QObject.
"""

from PySide6.QtCore import QEvent, QObject, QUrl
from PySide6.QtGui import QDesktopServices

from ..diagnostics import build_details, build_issue_url, check_form_url, make_report
from ..glossary import BUILTIN, path as glossary_path
from ..settings import data_dir
from .facts import gather
from .links import FORM_ENTRIES, FORM_URL, REPO, can_report
from .prompt_link import PromptLink


class Bridge(QObject):
    def __init__(self, full, pill, ctl, cfg, hook, pretty):
        super().__init__(full)
        self.full, self.pill, self.ctl, self.cfg, self.hook, self.pretty = full, pill, ctl, cfg, hook, pretty

        # ---------- controller to window ----------
        ctl.state_changed.connect(full.set_state)
        ctl.level.connect(full.set_level)
        ctl.ready.connect(full.set_engine_ready)
        ctl.error.connect(full.show_error)
        ctl.latched_changed.connect(full.set_latched)
        ctl.paused_changed.connect(full.set_paused)
        ctl.taught.connect(full.show_note)
        ctl.dictated.connect(full.show_result)
        ctl.result.connect(self._on_result)
        ctl.undelivered.connect(full.show_undelivered)
        ctl.hotkey_failed.connect(full.set_hotkey_error)
        ctl.hotkey_captured.connect(self._on_key)  # after __main__'s own handler has stored it
        ctl.logging_changed.connect(self._on_saving)
        ctl.history_changed.connect(self.push_history)
        ctl.taught.connect(self.push_words)

        # ---------- window to controller ----------
        full.pause_toggled.connect(ctl.toggle_pause)
        full.retry_requested.connect(ctl.start_engine)
        full.bind_requested.connect(hook.capture_next)
        full.bind_cancelled.connect(hook.cancel_capture)
        full.autopause_toggled.connect(self._set_autopause)
        full.logging_toggled.connect(ctl.set_logging)
        full.microphone_chosen.connect(self._set_microphone)
        full.microphones_wanted.connect(self._rescan)
        full.fix_submitted.connect(self._fix)
        full.history_delete_requested.connect(ctl.delete_history)
        full.history_clear_requested.connect(ctl.clear_history)
        full.saved_history_requested.connect(self._push_saved)
        full.word_saved.connect(self._save_word)
        full.word_removed.connect(self._remove_word)
        full.builtin_switched.connect(self._switch_builtin)
        full.open_requested.connect(self._open)
        full.checklist_hidden.connect(self._checklist_hidden)
        full.geometry_changed.connect(self._remember_place)
        full.report_requested.connect(self.report)
        ctl.ready.connect(self.push_details)
        ctl.error.connect(self.push_details)

        # ---------- the pill's panel has the same switches: keep both honest ----------
        pill.autopause_toggled.connect(full.set_autopause)

        self._query = ""
        full.set_hotkey_label(pretty(cfg.hotkey))
        full.set_autopause(cfg.auto_pause_fullscreen)
        full.set_saving(cfg.logging_enabled)
        full.show_checklist(not cfg.setup_done)
        full.restore_place(cfg.window_place)
        self._push_microphones(*ctl.microphones())
        self.push_words()
        self.push_details()
        self.prompt = PromptLink(full, pill, ctl, cfg)
        full.installEventFilter(self)

    def eventFilter(self, _source, e):
        if e.type() == QEvent.WindowActivate:  # glossary.json or the data folder may have changed meanwhile
            self.push_words()
            self.push_history()
            self.prompt.push()  # a key added with the window closed, or the model downloaded by Setup
        return False

    # ---------- controller to window ----------

    def _on_result(self, text: str, _confidence: float) -> None:
        if not text:
            self.full.show_result(None)

    def _on_key(self, _binding: str) -> None:
        self.full.set_hotkey_label(self.pretty(self.cfg.hotkey))

    def _on_saving(self, on: bool) -> None:
        self.full.set_saving(on)
        self.pill.logging.set_checked(on)
        self.push_history()

    def push_history(self) -> None:
        self.full.set_session_history(self.ctl.session.entries())
        if self.full.isVisible():  # reads the whole saved list; opening the window catches up
            self._push_saved(self._query)
            self.full.set_storage(*self.ctl.storage())
        if self.ctl.last_entry is None:
            self.pill.last_text = ""  # nothing left to teach against
            self.pill.edit_btn.hide()

    def _push_saved(self, query: str) -> None:
        self._query = query
        self.full.set_saved_history(*self.ctl.saved_history(query))

    def push_words(self, *_ignored) -> None:
        try:
            self.full.set_dictionary(self.ctl.glossary.user_words(), BUILTIN)
        except (OSError, ValueError) as e:
            self.full.set_dictionary_problem(str(e))

    # ---------- reports ----------

    def _facts(self):
        ctl = self.ctl
        return gather(ctl.engine_state, getattr(ctl.engine, "device", ""), self.cfg.model, ctl.last_error)

    def push_details(self, *_ignored) -> None:
        self.full.set_details(build_details(self._facts()))

    def report(self) -> None:
        """Also for the pill's panel and the tray, which should call open() first."""
        if can_report():
            facts = self._facts()
            r = make_report(facts, FORM_URL, FORM_ENTRIES)
            self.full.show_report(r.details, r.url, check_form_url(FORM_URL), build_issue_url(REPO, r.details))

    # ---------- window to controller ----------

    def _set_autopause(self, on: bool) -> None:
        self.cfg.auto_pause_fullscreen = on
        self.ctl.save_settings()
        self.pill.autopause.set_checked(on)

    def _fix(self, entry_id: str, typed: str, corrected: str, learn: bool) -> None:
        self.ctl.teach(typed, corrected, entry_id, learn)

    def _push_microphones(self, names: list, default: str) -> None:
        self.full.set_microphones(names, self.cfg.microphone, default)

    def _set_microphone(self, name: str) -> None:
        self.cfg.microphone = name
        self.ctl.save_settings()
        self._push_microphones(*self.ctl.microphones())

    def _rescan(self) -> None:
        self._push_microphones(*self.ctl.microphones(rescan=True))

    def _change_words(self, change, *args) -> None:
        try:
            change(*args)
        except (OSError, ValueError) as e:
            self.full.set_dictionary_problem(str(e))
        else:
            self.push_words()

    def _save_word(self, old: str, heard: str, meaning: str) -> None:
        self._change_words(self.ctl.glossary.add, heard, meaning, old)

    def _remove_word(self, heard: str) -> None:
        self._change_words(self.ctl.glossary.remove, heard)

    def _switch_builtin(self, word: str, on: bool) -> None:
        if on:
            self._change_words(self.ctl.glossary.remove, word)
        else:
            self._change_words(self.ctl.glossary.add, word, "")

    def _open(self, what: str) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir() if what == "data" else glossary_path())))

    def _checklist_hidden(self) -> None:
        self.cfg.setup_done = True
        self.ctl.save_settings()

    def _remember_place(self, place: str) -> None:
        self.cfg.window_place = place
        self.ctl.save_settings()


def connect(full, pill, ctl, cfg, hook, pretty) -> Bridge:
    """pretty turns a stored binding into a label (__main__.prettify)."""
    return Bridge(full, pill, ctl, cfg, hook, pretty)

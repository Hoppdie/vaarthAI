"""Joins prompt mode's settings card and the pill's switch to the settings and the controller."""

import threading

from PySide6.QtCore import QObject, Signal

from .. import keystore
from ..settings import PROMPT_APPS


class PromptLink(QObject):
    _downloaded = Signal(str)   # "" or what went wrong; from the download thread

    def __init__(self, full, pill, ctl, cfg):
        super().__init__(full)
        self.full, self.pill, self.ctl, self.cfg = full, pill, ctl, cfg
        self.card = full.settings.prompt
        self._downloading = False
        self._download_problem = ""

        card = self.card
        card.always_toggled.connect(self._set_always)
        pill.prompt_toggled.connect(self._set_always)
        card.apps_toggled.connect(self._set_in_apps)
        card.apps_changed.connect(self._set_apps)
        card.writer_chosen.connect(self._set_writer)
        card.key_saved.connect(self._save_key)
        card.other_changed.connect(self._set_other)
        card.download_requested.connect(self._download)
        self._downloaded.connect(self._on_downloaded)
        ctl.prompt_here.connect(pill.set_prompt_here)
        ctl.state_changed.connect(self._on_state)  # after the pill's own handler, which hides Copy
        self.push()

    def push(self) -> None:
        cfg, problem = self.cfg, self.ctl.prompts.problem()
        try:
            stored = cfg.prompt_writer != "local" and bool(keystore.get(cfg.prompt_writer))
        except OSError:
            stored = False
        from vaarthai_sidecar.promptgen import local_ready

        self.card.set_state(always=cfg.prompt_always, in_apps=cfg.prompt_in_apps, apps=cfg.prompt_apps,
                            writer=cfg.prompt_writer, local_ready=local_ready(), key_stored=stored,
                            url=cfg.prompt_other_url, model=cfg.prompt_other_model,
                            problem=self._download_problem or problem, downloading=self._downloading)
        self.pill.prompt.set_checked(cfg.prompt_always)

    def _on_state(self, state: str) -> None:
        entry = self.ctl.last_entry
        if state == "done" and entry is not None and entry.spoken:
            self.pill.offer_copy()  # it was typed as one paragraph: offer the version with line breaks

    def _changed(self) -> None:
        self.ctl.prompts.reset()
        self.ctl.save_settings()
        self.push()

    def _set_always(self, on: bool) -> None:
        self.cfg.prompt_always = on
        self._changed()
        problem = self.ctl.prompts.problem()
        if on and problem:  # say what is missing where it can be fixed
            self.pill.show_error("Set up prompt mode first", problem)
            self.full.open(near=self.pill.frameGeometry())
            self.full.go("settings")

    def _set_in_apps(self, on: bool) -> None:
        self.cfg.prompt_in_apps = on
        self._changed()

    def _set_apps(self, text: str) -> None:
        self.cfg.prompt_apps = text.strip() or PROMPT_APPS  # an empty list means: back to the usual ones
        self._changed()

    def _set_writer(self, writer: str) -> None:
        self.cfg.prompt_writer = writer
        self._download_problem = ""
        self._changed()

    def _set_other(self, url: str, model: str) -> None:
        from vaarthai_sidecar.promptgen import WriterError, check_address

        self._download_problem = ""
        if url:
            try:
                url = check_address(url)
            except WriterError as e:
                self._download_problem = str(e)
                self.push()
                return
        self.cfg.prompt_other_url, self.cfg.prompt_other_model = url, model
        self._changed()

    def _save_key(self, which: str, key: str) -> None:
        try:
            keystore.put(which, key)
        except (OSError, ValueError) as e:
            self._download_problem = f"The key wasn't saved: {e}"
        else:
            self._download_problem = ""
        self._changed()

    def _download(self) -> None:
        if self._downloading:
            return
        self._downloading, self._download_problem = True, ""
        self.push()
        threading.Thread(target=self._fetch, daemon=True, name="prompt-download").start()

    def _fetch(self) -> None:
        from vaarthai_sidecar.promptgen import download_local

        try:
            download_local()
        except Exception as e:  # network, disk full, the server
            self._downloaded.emit(f"The download stopped ({type(e).__name__}). Check the connection and the free "
                                  "space, then click Download again: it continues where it stopped.")
        else:
            self._downloaded.emit("")

    def _on_downloaded(self, problem: str) -> None:
        self._downloading, self._download_problem = False, problem
        self._changed()

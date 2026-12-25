"""The pill's shortcut label and choosing a new shortcut. A mixin of widget.GlassWindow."""


class ShortcutMixin:
    def set_hotkey_label(self, label: str):
        self._hotkey_label = label
        self.panel.set_hotkey(label)
        self._bind_wait.stop()
        self.keychip.setText(label)
        self.keychip.set_listening(False)
        if self.state == "idle":
            self._idle_text()

    def _idle_text(self):
        if self._hotkey_error:
            text = "Shortcut isn’t working. Restart VaarthAI"
        elif self.paused:
            text = "Dictation paused"
        else:
            text = f"Hold {self._hotkey_label} to talk"
        self.label.setText(text)

    def set_hotkey_error(self, message: str):
        self._hotkey_error = message
        self.label.setToolTip(message)
        if self.state in ("idle", "loading"):
            self._idle_text()

    def _disarm(self):
        self.keychip.setText(self._hotkey_label)     # text first: the new colour is for the new text
        self.keychip.set_listening(False)
        self._bind_wait.stop()
        self.bind_cancelled.emit()

    def _on_bind_clicked(self):
        if self.keychip.listening:
            self._disarm()
        else:
            self.keychip.setText("Press a key…")
            self._bind_wait.start()
            self.keychip.set_listening(True)
            self.bind_requested.emit()


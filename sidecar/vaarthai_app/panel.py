"""The settings panel that grows out of the pill: the few things people change often.
Everything else is in the full window."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout

from .controls import CapsuleButton, KeyChip, Switch
from .glass import FONT_FAMILY, RADIUS_SURFACE, GlassFrame

# scoped to QLabel: a bare declaration also restyles the label's tooltip
_LABEL = "QLabel { color: rgba(255,255,255,0.95); background: transparent; }"
_CAPTION = "QLabel { color: rgba(255,255,255,0.78); background: transparent; }"


class SettingsPanel(GlassFrame):
    def __init__(self, width: int, hotkey: str):
        super().__init__(RADIUS_SURFACE, "thick")
        self.setFixedWidth(width)
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(16, 10, 16, 12)
        self._box.setSpacing(0)

        self.keychip = KeyChip(hotkey)
        self._row("Shortcut", self.keychip)
        self.pause_btn = CapsuleButton("Pause")
        self._row("Dictation", self.pause_btn)
        self.autopause = Switch(True)
        self._row("Pause in full-screen apps", self.autopause)
        self.prompt = Switch(False)
        self._row("Prompt mode", self.prompt,
                  "Turns what you say into a clear prompt for an AI coding tool. Also on by itself in coding apps.")
        self.logging = Switch(False)
        # consent: said where the choice is made, not in a tooltip
        self._row("Save recordings on this PC", self.logging,
                  "Keeps your audio and its text, for training a better model later. Never uploaded.")
        self.quit_btn = CapsuleButton("Quit VaarthAI", danger=True)
        self._row("Stop VaarthAI", self.quit_btn)

        self._box.addSpacing(6)
        self.hint = self._caption("")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet(
            _CAPTION + "QLabel { border-top: 1px solid rgba(255,255,255,0.10); padding-top: 8px; }"
        )
        self._box.addWidget(self.hint)
        self.set_hotkey(hotkey)

    def _caption(self, text: str) -> QLabel:
        lab = QLabel(text)
        lab.setFont(QFont(FONT_FAMILY, 9))
        lab.setWordWrap(True)  # never clip: the panel sizes to its content
        lab.setStyleSheet(_CAPTION)
        return lab

    def _row(self, text: str, control, detail: str = "") -> None:
        r = QHBoxLayout()
        r.setContentsMargins(0, 6, 0, 2 if detail else 6)
        lab = QLabel(text)
        lab.setFont(QFont(FONT_FAMILY, 10))
        lab.setStyleSheet(_LABEL)
        r.addWidget(lab)
        r.addStretch(1)
        r.addWidget(control)
        self._box.addLayout(r)
        control.setAccessibleName(text)
        if detail:
            control.setAccessibleDescription(detail)
            self._box.addWidget(self._caption(detail))
            self._box.addSpacing(6)

    def set_hotkey(self, label: str) -> None:
        self.hint.setText(f"Double-tap {label} to talk hands-free. Press it once to stop.")

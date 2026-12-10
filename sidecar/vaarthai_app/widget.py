"""The floating dictation pill + settings panel, in Liquid Glass.

Layer map (liquid-glass skill): the pill is the one persistent floating
control -> regular glass. The settings panel is contextual, text-dense and
grows out of the pill -> thick glass. Everything inside them (buttons,
switch, keycap, badge) is a fill, never a second glass layer. Material
rendering lives in glass.py, painted controls in controls.py.
"""

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication
from PySide6.QtWidgets import (QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton,
                               QVBoxLayout)

from .controls import REC, WARN, Badge, IconButton, KeyChip, Switch, Waveform
from .glass import FONT_FAMILY, RADIUS_SURFACE, SHADOW_BLUR, SHADOW_OFFSET_Y, GlassFrame, GlassHost

PILL_W, PILL_H = 300, 48
MARGIN = SHADOW_BLUR                       # room for the shadow around the surfaces
MARGIN_BOTTOM = SHADOW_BLUR + SHADOW_OFFSET_Y
GAP = 10                                   # pill <-> panel
SCREEN_INSET = 18                          # pill distance from the work-area bottom
LOW_CONFIDENCE = 0.6                       # below this, nudge the user to check the result
_QWIDGETSIZE_MAX = (1 << 24) - 1

_LABEL_MUTED = "color: rgba(255,255,255,0.80); background: transparent;"
_LABEL_HI = "color: rgba(255,255,255,0.95); background: transparent;"
_CAPTION = "color: rgba(255,255,255,0.55); background: transparent;"


def _capsule_button(text: str, color: str, fill: str, border: str, hover: str) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    b.setFont(QFont(FONT_FAMILY, 9))
    # Qt drops a border-radius larger than half the height (square corners),
    # so pin the height and keep the radius just under half of it
    b.setFixedHeight(26)
    b.setStyleSheet(
        f"QPushButton {{ color: {color}; background: {fill}; border: 1px solid {border};"
        " border-radius: 12px; padding: 0 14px; }"
        f"QPushButton:hover {{ background: {hover}; }}"
        "QPushButton:pressed { padding-top: 1px; }"
    )
    return b


class GlassWindow(GlassHost):
    flag_clicked = Signal()
    pause_toggled = Signal()
    bind_requested = Signal()
    bind_cancelled = Signal()
    autopause_toggled = Signal(bool)
    logging_toggled = Signal(bool)
    moved = Signal(int, int)  # pill's new top-left after the user drags it
    quit_requested = Signal()
    edit_requested = Signal()

    def __init__(self):
        # WindowDoesNotAcceptFocus -> WS_EX_NOACTIVATE: clicking the widget must
        # never move focus away from the app the user is dictating into.
        super().__init__(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.state = "loading"
        self.paused = False
        self.settings_open = False
        self._panel_above = True
        self._engine_ok = False  # set by set_ready_hint once the model loads
        self._drag_at: QPoint | None = None
        self._hotkey_label = "Right Ctrl"
        self._hotkey_error = ""  # sticky: replaces the idle hint if the hotkey is dead
        self._saved_pill: QPoint | None = None
        self._dragged = False
        self._fade: QPropertyAnimation | None = None
        self.last_text = ""  # last typed result; the pen button teaches against it
        self._build()
        self.setFixedSize(PILL_W + 2 * MARGIN, self._collapsed_h())

    # ----- layout -----

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN_BOTTOM)
        root.setSpacing(GAP)

        self.pill = GlassFrame(PILL_H / 2, "regular")
        self.pill.setFixedSize(PILL_W, PILL_H)
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(8, 0, 8, 0)  # badge box carries 2px ring margin
        pl.setSpacing(10)

        self.badge = Badge()
        pl.addWidget(self.badge)

        self.label = QLabel("Starting engine…")
        self.label.setFont(QFont(FONT_FAMILY, 10))
        self.label.setStyleSheet(_LABEL_MUTED)
        pl.addWidget(self.label, 1)

        self.wave = Waveform()
        self.wave.hide()
        pl.addWidget(self.wave, 1)

        self.edit_btn = IconButton("pen")
        self.edit_btn.hide()
        self.edit_btn.setToolTip("Teach: fix the last result (slang is learned)")
        self.edit_btn.clicked.connect(self.edit_requested.emit)
        pl.addWidget(self.edit_btn)

        self.flag_btn = IconButton("flag")
        self.flag_btn.hide()
        self.flag_btn.clicked.connect(self._on_flag)
        pl.addWidget(self.flag_btn)

        self.menu_btn = IconButton("dots")
        self.menu_btn.clicked.connect(self.toggle_settings)
        pl.addWidget(self.menu_btn)

        # settings panel: thick tier, concentric with the pill (same width)
        self.panel = GlassFrame(RADIUS_SURFACE, "thick")
        self.panel.setFixedWidth(PILL_W)
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(16, 14, 16, 12)
        v.setSpacing(2)

        sec = QLabel("PUSH TO TALK")
        f = QFont(FONT_FAMILY, 7)
        f.setWeight(QFont.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        sec.setFont(f)
        sec.setStyleSheet(_CAPTION)
        v.addWidget(sec)
        v.addSpacing(6)

        def row(label_text, widget):
            r = QHBoxLayout()
            lab = QLabel(label_text)
            lab.setFont(QFont(FONT_FAMILY, 10))
            lab.setStyleSheet(_LABEL_HI)
            r.addWidget(lab)
            r.addStretch(1)
            r.addWidget(widget)
            r.setContentsMargins(0, 6, 0, 6)
            v.addLayout(r)

        self.keychip = KeyChip(self._hotkey_label)
        self.keychip.clicked.connect(self._on_bind_clicked)
        row("Keybind", self.keychip)

        self.autopause = Switch(True)
        self.autopause.toggled.connect(self.autopause_toggled.emit)
        row("Pause in fullscreen apps", self.autopause)

        self.logging = Switch(False)
        self.logging.setToolTip("Keeps audio + text in the local data/ folder for fine-tuning. Never uploaded.")
        self.logging.toggled.connect(self.logging_toggled.emit)
        row("Save recordings for training", self.logging)

        self.pause_btn = _capsule_button(
            "Pause", "rgba(255,255,255,0.92)", "rgba(255,255,255,0.10)",
            "rgba(255,255,255,0.14)", "rgba(255,255,255,0.18)",
        )
        self.pause_btn.clicked.connect(self.pause_toggled.emit)
        row("Dictation", self.pause_btn)

        self.quit_btn = _capsule_button(
            "Quit VaarthAI", "#ff6961", "rgba(255,69,58,0.14)",
            "rgba(255,69,58,0.30)", "rgba(255,69,58,0.24)",
        )
        self.quit_btn.clicked.connect(self.quit_requested.emit)
        row("Close the app", self.quit_btn)

        v.addSpacing(6)
        self.hint = QLabel("Hold to talk · double-tap for hands-free")
        self.hint.setFont(QFont(FONT_FAMILY, 8))
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setWordWrap(True)  # never clip: the panel sizes to its content
        self.hint.setStyleSheet(
            _CAPTION + "border-top: 1px solid rgba(255,255,255,0.10); padding-top: 8px;"
        )
        v.addWidget(self.hint)

        self.panel.hide()
        root.addWidget(self.panel)
        root.addWidget(self.pill)

    def _collapsed_h(self) -> int:
        return MARGIN + PILL_H + MARGIN_BOTTOM

    def _panel_h(self) -> int:
        if self.panel.hasHeightForWidth():
            return self.panel.heightForWidth(PILL_W)
        return self.panel.sizeHint().height()

    # ----- window plumbing -----

    def showEvent(self, e):
        super().showEvent(e)
        if not e.spontaneous():
            if not self._place_saved():
                self._place_bottom_center()

    def restore_position(self, x: int, y: int) -> None:
        """Pill top-left from settings; -1 means never dragged."""
        self._saved_pill = QPoint(x, y) if x >= 0 and y >= 0 else None

    def _place_saved(self) -> bool:
        # only if the pill would still be fully on a screen (monitor unplugged,
        # resolution changed -> fall back to bottom centre)
        if self._saved_pill is None:
            return False
        pill = QRect(self._saved_pill, QSize(PILL_W, PILL_H))
        screen = QGuiApplication.screenAt(pill.center())
        if screen is None or not screen.availableGeometry().contains(pill):
            return False
        self.move(pill.x() - MARGIN, pill.y() - MARGIN)
        return True

    def _place_bottom_center(self):
        screen = self.screen().availableGeometry()
        pill_top = screen.bottom() - SCREEN_INSET - PILL_H
        self.move(screen.center().x() - self.width() // 2, pill_top - MARGIN)

    def _set_height_keep(self, new_h: int, new_y: int) -> None:
        """Resize + move in one step so the pill never jumps on screen."""
        g = self.geometry()
        self.setMinimumHeight(0)
        self.setMaximumHeight(_QWIDGETSIZE_MAX)
        self.setGeometry(g.x(), new_y, g.width(), new_h)
        self.setFixedHeight(new_h)

    def toggle_settings(self):
        if self.settings_open:
            self._close_panel()
        else:
            self._open_panel()

    def _open_panel(self):
        self.settings_open = True
        ph = self._panel_h()
        self.panel.setFixedHeight(ph)
        # the panel grows out of the pill: upward (the pill lives at the screen
        # bottom), downward only if the user dragged the pill near the top
        pill_top = self.mapToGlobal(self.pill.pos()).y()
        self._panel_above = pill_top - GAP - ph >= self.screen().availableGeometry().top()
        root = self.layout()
        root.removeWidget(self.panel)
        root.insertWidget(0 if self._panel_above else 1, self.panel)
        new_h = self._collapsed_h() + GAP + ph
        y = self.y() - (ph + GAP) if self._panel_above else self.y()
        self._set_height_keep(new_h, y)
        self.panel.show()
        self._fade_in(self.panel)

    def _close_panel(self):
        self.settings_open = False
        # closing the panel must always disarm a pending key capture
        if self.keychip.listening:
            self.keychip.set_listening(False)
            self.keychip.setText(self._hotkey_label)
            self.bind_cancelled.emit()
        ph = self.panel.height()
        self.panel.hide()
        y = self.y() + ph + GAP if self._panel_above else self.y()
        self._set_height_keep(self._collapsed_h(), y)

    def _fade_in(self, w):
        # opacity-only motion: reads fine with reduced-motion preferences too
        effect = QGraphicsOpacityEffect(w)
        w.setGraphicsEffect(effect)
        self._fade = QPropertyAnimation(effect, b"opacity", self)
        self._fade.setDuration(180)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.finished.connect(lambda: w.setGraphicsEffect(None))
        self._fade.start()

    # drag anywhere on the pill
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_at = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False

    def mouseMoveEvent(self, e):
        if self._drag_at is not None:
            self.move(e.globalPosition().toPoint() - self._drag_at)
            self._dragged = True

    def mouseReleaseEvent(self, _):
        self._drag_at = None
        if self._dragged:
            self._dragged = False
            pill = self.mapToGlobal(self.pill.pos())
            self._saved_pill = pill
            self.moved.emit(pill.x(), pill.y())

    # ----- state API (wired to Controller signals) -----

    def set_hotkey_label(self, label: str):
        self._hotkey_label = label
        self.keychip.setText(label)
        self.keychip.set_listening(False)
        if self.state == "idle":
            self._idle_text()

    def _idle_text(self):
        if self._hotkey_error:
            text = "Hotkey unavailable — restart VaarthAI"
        elif self.paused:
            text = "Paused"
        else:
            text = f"Hold {self._hotkey_label} to talk"
        self.label.setText(text)

    def set_hotkey_error(self, message: str):
        self._hotkey_error = message
        self.label.setToolTip(message)
        if self.state in ("idle", "loading"):
            self._idle_text()

    def set_state(self, state: str):
        self.state = state
        self.badge.set_state(state)
        recording = state == "recording"
        # pen stays available after a result (teaching takes longer than the
        # result's linger) until the next recording replaces it
        self.edit_btn.setVisible(bool(self.last_text) and not recording)
        if recording:
            self._set_nudge(False)  # a new utterance supersedes the doubtful one
        self.wave.setVisible(recording)
        self.label.setVisible(not recording)
        if recording:
            self.wave.start()
        else:
            self.wave.stop()
        if state == "idle":
            self._idle_text()
            # result text is drawn bright; reset even if _after_result was skipped
            self.label.setStyleSheet(_LABEL_MUTED)
            self.flag_btn.hide()
            self.flag_btn.active = False
        elif state == "loading":
            self.label.setText("Starting engine…")
        elif state == "transcribing":
            self.label.setText("Transcribing…")
        glow = QColor(REC)
        glow.setAlpha(140 if recording else 0)
        self.pill.glow = glow
        self.pill.update()
        self.setWindowOpacity(0.55 if self.paused and state == "idle" else 1.0)

    def show_result(self, text: str, confidence: float):
        shown = text if text else "…"
        fm = QFontMetrics(self.label.font())
        self.label.setText(fm.elidedText(shown, Qt.ElideRight, 190))
        self.label.setStyleSheet(_LABEL_HI)
        doubtful = 0 <= confidence < LOW_CONFIDENCE
        if text:
            self.last_text = text
            self.edit_btn.show()
            self.flag_btn.show()
            # low confidence: light the pen amber so the fix is one obvious click
            self._set_nudge(doubtful)
        QTimer.singleShot(4000 if doubtful else 1600, self._after_result)

    def _set_nudge(self, on: bool):
        self.edit_btn.active = on
        self.edit_btn.accent = WARN
        self.edit_btn.setToolTip(
            "Not sure about this one — click to fix it" if on
            else "Teach: fix the last result (slang is learned)"
        )
        self.edit_btn.update()

    def show_note(self, message: str):
        """Brief confirmation (e.g. a learned word) while nothing else is showing."""
        self._set_nudge(False)  # the doubtful result has been dealt with
        if self.state not in ("idle", "done"):
            return
        fm = QFontMetrics(self.label.font())
        self.label.setText(fm.elidedText(message, Qt.ElideRight, 190))
        self.label.setStyleSheet(_LABEL_HI)
        QTimer.singleShot(2600, lambda: self.state == "idle" and self.set_state("idle"))

    def _after_result(self):
        if self.state == "done":
            self.set_state("idle")

    def show_error(self, message: str):
        fm = QFontMetrics(self.label.font())
        self.label.setText(fm.elidedText(message, Qt.ElideRight, 210))
        # only clear if nothing moved on (a new recording, or a fatal engine
        # error that should stay visible)
        QTimer.singleShot(2800, self._clear_error)

    def _clear_error(self):
        if self.state == "error" and self._engine_ok:
            self.set_state("idle")

    def set_latched(self, v: bool):
        self.badge.latched = v
        self.badge.update()

    def set_paused(self, v: bool):
        self.paused = v
        self.pause_btn.setText("Resume" if v else "Pause")
        if self.state == "idle":
            self._idle_text()
        self.setWindowOpacity(0.55 if v else 1.0)

    def set_ready_hint(self, model: str, device: str):
        self._engine_ok = True
        self.hint.setText(f"{model} · {device.upper()}  ·  double-tap for hands-free")

    def _on_flag(self):
        self.flag_btn.active = True
        self.flag_btn.update()
        self.flag_clicked.emit()

    def _on_bind_clicked(self):
        if self.keychip.listening:
            self.keychip.set_listening(False)
            self.keychip.setText(self._hotkey_label)
            self.bind_cancelled.emit()
        else:
            self.keychip.set_listening(True)
            self.keychip.setText("press any key…")
            self.bind_requested.emit()

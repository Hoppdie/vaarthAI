"""The floating dictation pill + settings panel, in Liquid Glass.

Layer map (liquid-glass skill): the pill is the one persistent floating
control -> regular glass. The settings panel is contextual, text-dense and
grows out of the pill -> thick glass. Everything inside them (buttons,
switch, keycap, badge) is a fill, never a second glass layer. Material
rendering lives in glass.py, painted controls in controls.py, easing in motion.py.
"""

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from .controls import REC, TEXT_HI, TEXT_MID, WARN, FadeLabel, IconButton
from .glass import (FONT_FAMILY, RADIUS_SURFACE, SHADOW_BLUR, SHADOW_OFFSET_Y, GlassFrame, GlassHost,
                    paint_glass, paint_shadow)
from .indicators import Badge, Waveform
from .motion import PANEL_CLOSE, PANEL_OPEN, Eased, lerp, ramp
from .panel import SettingsPanel

PILL_W, PILL_H = 340, 48
MARGIN = SHADOW_BLUR                       # room for the shadow around the surfaces
MARGIN_BOTTOM = SHADOW_BLUR + SHADOW_OFFSET_Y
GAP = 10                                   # pill <-> panel
SCREEN_INSET = 18                          # pill distance from the work-area bottom
LOW_CONFIDENCE = 0.6                       # below this, nudge the user to check the result
BIND_TIMEOUT_MS = 10_000                   # give up waiting for a new shortcut
_QWIDGETSIZE_MAX = (1 << 24) - 1


class _Stage(QWidget):
    """The middle of the pill: label and result buttons, with the waveform laid
    over the whole width so nothing shifts when they trade places."""

    def __init__(self, wave: Waveform, parent=None):
        super().__init__(parent)
        self._wave = wave
        wave.setParent(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        h = self._wave.height()
        self._wave.setGeometry(0, (self.height() - h) // 2, self.width(), h)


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
    copy_requested = Signal()       # the text that could not be typed
    open_full_requested = Signal()

    def __init__(self):
        # WindowDoesNotAcceptFocus -> WS_EX_NOACTIVATE: clicking the widget must
        # never move focus away from the app the user is dictating into.
        super().__init__(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_AlwaysShowToolTips)  # Qt skips tooltips in windows that are never active
        self.state = "loading"
        self.paused = False
        self.settings_open = False
        self._panel_above = True
        self._stepped = 0        # how far the pill moved to make room for the panel
        self._engine_ok = False  # set by set_ready_hint once the model loads
        self._drag_at: QPoint | None = None
        self._hotkey_label = "Right Ctrl"
        self._hotkey_error = ""  # sticky: replaces the idle hint if the hotkey is dead
        self._saved_pill: QPoint | None = None
        self._dragged = False
        # settings panel: 0 in the pill .. 1 open; eps is a fraction of its travel
        self._grow = Eased(self, self._grow_changed, eps=0.0015)
        self._content: QImage | None = None              # the panel's controls while it is moving
        self._grown = QRect()                            # what the last growing frame covered
        # one timer for every passing message, so an old one can't cut a new one short
        self._linger = QTimer(self, singleShot=True, timeout=self._message_over)
        self.last_text = ""  # last typed result; the pen button teaches against it
        self._bind_wait = QTimer(self, singleShot=True, interval=BIND_TIMEOUT_MS,
                                 timeout=lambda: self.keychip.listening and self._disarm())
        self._stop_tip = QTimer(self, singleShot=True, interval=2200, timeout=self._show_wave)
        self._build()
        self.setFixedSize(PILL_W + 2 * MARGIN, self._collapsed_h())

    # ----- layout -----

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN_BOTTOM)
        root.setSpacing(GAP)

        self.pill = GlassFrame(PILL_H / 2, "regular", interactive=True)
        self.pill.setFixedSize(PILL_W, PILL_H)
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(8, 0, 8, 0)  # badge box carries 2px ring margin
        pl.setSpacing(10)

        self.badge = Badge()
        pl.addWidget(self.badge)

        self.wave = Waveform()
        stage = _Stage(self.wave)
        pl.addWidget(stage, 1)
        sl = QHBoxLayout(stage)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)

        self.label = FadeLabel("Loading speech model…")
        self.label.setFont(QFont(FONT_FAMILY, 10))
        self.pill.hovered.connect(self.label.lift)
        sl.addWidget(self.label, 1)

        # the flag comes and goes with a result; outermost, so the pen (which
        # stays) doesn't jump sideways when it leaves
        self.flag_btn = IconButton("flag")
        self.flag_btn.hide()
        self.flag_btn.clicked.connect(self._on_flag)
        sl.addWidget(self.flag_btn)

        self.edit_btn = IconButton("pen")
        self.edit_btn.hide()
        self.edit_btn.setToolTip("Correct a word in the last result")
        self.edit_btn.clicked.connect(self.edit_requested.emit)
        sl.addWidget(self.edit_btn)

        self.copy_btn = IconButton("copy")
        self.copy_btn.hide()
        self.copy_btn.setToolTip("Copy text")
        self.copy_btn.clicked.connect(self._on_copy)
        sl.addWidget(self.copy_btn)

        self.full_btn = IconButton("expand")
        self.full_btn.setToolTip("Open the full window")
        self.full_btn.clicked.connect(self.open_full_requested.emit)
        pl.addWidget(self.full_btn)
        pl.setSpacing(6)

        self.menu_btn = IconButton("dots")
        self.menu_btn.setToolTip("Show settings")
        self.menu_btn.clicked.connect(self.toggle_settings)
        pl.addWidget(self.menu_btn)

        for b, name in ((self.flag_btn, "Mark the last result as wrong"), (self.edit_btn, "Correct a word"),
                        (self.copy_btn, "Copy text"), (self.full_btn, "Open the full window"),
                        (self.menu_btn, "Show settings")):
            b.setAccessibleName(name)
        self.flag_btn.setToolTip("Mark the last result as wrong")

        # moves anywhere on the pill reach it, so the light can follow the pointer
        for w in self.pill.findChildren(QWidget):
            w.setMouseTracking(True)

        # settings panel: thick tier, concentric with the pill (same width)
        self.panel = SettingsPanel(PILL_W, self._hotkey_label)
        self.keychip, self.pause_btn = self.panel.keychip, self.panel.pause_btn
        self.autopause, self.logging = self.panel.autopause, self.panel.logging
        self.quit_btn = self.panel.quit_btn
        self.keychip.clicked.connect(self._on_bind_clicked)
        self.autopause.toggled.connect(self.autopause_toggled.emit)
        self.logging.toggled.connect(self.logging_toggled.emit)
        self.pause_btn.clicked.connect(self.pause_toggled.emit)
        self.quit_btn.clicked.connect(self.quit_requested.emit)

        self.panel.setParent(self)       # joins the layout only while it is open
        self.panel.hide()
        # hidden, it still holds its place while its image grows out of the pill
        policy = self.panel.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.panel.setSizePolicy(policy)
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
        # negative is fine: a monitor can be left of or above the main one
        self._saved_pill = None if (x, y) == (-1, -1) else QPoint(x, y)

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
        if self._drag_at is not None:       # the grip stays on the same spot of the pill
            self._drag_at -= QPoint(0, new_y - g.y())
        self.sampler.hold = True            # one resample below, not one per move and resize
        self.setMinimumHeight(0)
        self.setMaximumHeight(_QWIDGETSIZE_MAX)
        self.setGeometry(g.x(), new_y, g.width(), new_h)
        self.setFixedHeight(new_h)
        self.sampler.hold = False
        self.sampler.refresh()

    # ----- settings panel -----

    def toggle_settings(self):
        if self.settings_open:
            self._close_panel()
        else:
            self._open_panel()

    def _open_panel(self):
        self.settings_open = True
        if self._content is None:           # fully closed, not caught halfway
            self._make_room()
            self._lift_off()
        self._grow.to(1.0, PANEL_OPEN, self._land)

    def _close_panel(self):
        self.settings_open = False
        # closing the panel must always disarm a pending key capture
        if self.keychip.listening:
            self._disarm()
        if self._content is None:           # fully open, not caught halfway
            self._lift_off()
        self._grow.to(0.0, PANEL_CLOSE, self._land)

    def _make_room(self):
        ph = self._panel_h()
        # whole pixels at every Windows scale (100-200 % in steps of 25), so the
        # pill doesn't shift by half a pixel when the window grows
        ph += -(ph + GAP) % 4
        self.panel.setFixedHeight(ph)
        # the panel grows out of the pill: upward (the pill lives at the screen
        # bottom), downward only if the user dragged the pill near the top
        pill_top = self.mapToGlobal(self.pill.pos()).y()
        area = self.screen().availableGeometry()
        above, below = pill_top - GAP - area.top(), area.bottom() - (pill_top + PILL_H + GAP)
        self._panel_above = above >= ph or above >= below
        # a small screen with the pill in the middle: neither side is tall enough,
        # so the pill steps aside while the panel is open
        self._stepped = min(0, below - ph) if not self._panel_above else max(0, ph - above)
        root = self.layout()
        root.insertWidget(0 if self._panel_above else 1, self.panel)
        new_h = self._collapsed_h() + GAP + ph
        y = (self.y() - (ph + GAP) if self._panel_above else self.y()) + self._stepped
        self._set_height_keep(new_h, y)
        root.activate()

    def _lift_off(self):
        """Swap the live panel for an image of its controls: a frame of the
        motion then costs one image copy, not a repaint of every control."""
        dpr = self.devicePixelRatioF()
        self._content = QImage(self.panel.size() * dpr, QImage.Format_ARGB32_Premultiplied)
        self._content.setDevicePixelRatio(dpr)
        self._content.fill(Qt.transparent)
        self.panel.bare = True
        self.panel.render(self._content, QPoint(), renderFlags=QWidget.DrawChildren)
        self.panel.bare = False
        self.panel.hide()
        self.sampler.hold = True
        self._grown = self._grow_rect().toAlignedRect()

    def _land(self):
        """The panel has arrived: fully open, or back inside the pill."""
        self._content = None
        self.sampler.hold = False
        if self.settings_open:
            self.panel.show()
            self.sampler.refresh()
        else:
            ph = self.panel.height()
            y = (self.y() + ph + GAP if self._panel_above else self.y()) - self._stepped
            self._stepped = 0
            self.layout().removeWidget(self.panel)
            self._set_height_keep(self._collapsed_h(), y)
        self.update()

    def _grow_rect(self) -> QRectF:
        """The panel's outline on its way from the pill's outline to its own."""
        t = self._grow.value
        a, b = QRectF(self.pill.geometry()), QRectF(self.panel.geometry())
        # leaves the pill's edge a little narrower than it, then fills out
        inset = 10 * (1 - ramp(t, 0.0, 0.7))
        top, bottom = lerp(a.top(), b.top(), t), lerp(a.bottom(), b.bottom(), t)
        return QRectF(b.left() + inset, top, b.width() - 2 * inset, bottom - top)

    def _grow_changed(self):
        if self._content is None:
            return
        now = self._grow_rect().toAlignedRect()
        self.update(self._grown.united(now).adjusted(-MARGIN, -MARGIN, MARGIN, MARGIN_BOTTOM))
        self._grown = now

    def paintEvent(self, e):
        super().paintEvent(e)
        if self._content is None or not self._grow.value:
            return
        # painted by the window, so it comes out from behind the pill
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t, r = self._grow.value, self._grow_rect()
        p.setOpacity(ramp(t, 0.0, 0.15))
        paint_shadow(p, r, RADIUS_SURFACE, self.devicePixelRatioF(), self.panel.width(), self.panel.height())
        paint_glass(p, r, RADIUS_SURFACE, "thick", self.sampler, self.mapToGlobal(QPoint(0, 0)))
        # the controls sit still; the edge uncovers them as they come up
        p.setClipRect(r.adjusted(0, 6, 0, -6))
        p.setOpacity(ramp(t, 0.45, 0.95))
        p.drawImage(QPointF(self.panel.pos()), self._content)

    # drag anywhere on the pill
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_at = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False
            self.pill.set_held(self.pill.underMouse())

    def mouseMoveEvent(self, e):
        if self._drag_at is not None:
            self.move(e.globalPosition().toPoint() - self._drag_at)
            self._dragged = True

    def mouseReleaseEvent(self, _):
        self._drag_at = None
        self.pill.set_held(False)
        if self._dragged:
            self._dragged = False
            self._stepped = 0       # where the user puts it is where it stays
            pill = self.mapToGlobal(self.pill.pos())
            self._saved_pill = pill
            self.moved.emit(pill.x(), pill.y())

    # ----- state API (wired to Controller signals) -----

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

    def set_state(self, state: str):
        self.state = state
        if state not in ("done", "error"):
            self._linger.stop()     # moved on: whatever was showing has been replaced
        self.badge.set_state(state)
        recording = state == "recording"
        # pen stays available after a result (teaching takes longer than the
        # result's linger) until the next recording replaces it
        self.edit_btn.reveal(bool(self.last_text) and not recording)
        if state != "error":
            self.copy_btn.reveal(False)
        self._stop_tip.stop()
        if recording:
            self._set_nudge(False)  # a new utterance supersedes the doubtful one
            self.wave.start()
        else:
            self.wave.stop()
        self.label.conceal(recording)
        if state == "idle":
            self._idle_text()
            # result text is drawn bright; reset even if _after_result was skipped
            self.label.set_color(TEXT_MID)
            self.flag_btn.reveal(False)
            self.flag_btn.active = False
        elif state == "loading":
            self.label.setText("Loading speech model…")
        elif state == "transcribing":
            self.label.setText("Writing in English…")
            self.label.set_color(TEXT_MID)
        self.pill.glow = QColor(REC.red(), REC.green(), REC.blue(), 140 if recording else 0)

    def show_result(self, text: str, confidence: float):
        self.label.setText(text if text else "No speech heard")
        self.label.set_color(TEXT_HI)
        doubtful = 0 <= confidence < LOW_CONFIDENCE
        if text:
            self.last_text = text
            self.edit_btn.reveal(True)
            # marking is only kept with a saved recording
            self.flag_btn.reveal(self.logging.is_checked())
            # low confidence: light the pen amber so the fix is one obvious click
            self._set_nudge(doubtful)
        self._linger.start(4000 if doubtful else 1600)

    def _set_nudge(self, on: bool):
        self.edit_btn.active = on
        self.edit_btn.accent = WARN
        self.edit_btn.setToolTip(
            "Check this result and correct any wrong word" if on
            else "Correct a word in the last result"
        )

    def show_note(self, message: str):
        """Brief confirmation (e.g. a learned word) while nothing else is showing."""
        self._set_nudge(False)  # the doubtful result has been dealt with
        if self.state not in ("idle", "done"):
            return
        self.label.setText(message)
        self.label.set_color(TEXT_HI)
        self._linger.start(2600)

    def show_error(self, message: str, advice: str = ""):
        self.label.setText(message)
        self.label.setToolTip(advice or message)
        self.label.set_color(TEXT_HI)
        self._linger.start(5000)

    def show_undelivered(self, text: str, message: str, advice: str):
        """The words exist but were not typed: say why, and offer them."""
        self.last_text = text
        self.show_error(message, advice)
        self.copy_btn.reveal(True)
        self._linger.start(20_000)

    def _on_copy(self):
        self.copy_requested.emit()
        self.copy_btn.reveal(False)
        self.label.setText("Copied")
        self._linger.start(1600)

    def _message_over(self):
        # a fatal engine error stays visible
        if self.state in ("idle", "done") or (self.state == "error" and self._engine_ok):
            self.set_state("idle")

    def set_latched(self, v: bool):
        self.badge.latched = v
        if v and self.state == "recording":  # hands-free: say how to stop, then show the voice
            self.wave.stop()
            self.label.conceal(False)
            self.label.setText(f"Press {self._hotkey_label} to stop")
            self.label.set_color(TEXT_HI)
            self._stop_tip.start()

    def _show_wave(self):
        if self.state == "recording":
            self.label.conceal(True)
            self.wave.start()

    def set_paused(self, v: bool):
        self.paused = v
        self.pause_btn.setText("Resume" if v else "Pause")
        # the glass stays solid and "Paused" readable; only the emblem dims
        self.badge.set_asleep(v)
        self.sampler.set_slow(v)
        if self.state == "idle":
            self._linger.stop()
            self._idle_text()
            self.label.set_color(TEXT_MID)

    def set_ready_hint(self, model: str, device: str):
        self._engine_ok = True
        slow = "" if device == "cuda" else " No NVIDIA card found, so this will be slow."
        self.menu_btn.setToolTip(f"Show settings ({model}, {device.upper()}).{slow}")

    def _on_flag(self):
        self.flag_btn.active = True
        self.flag_clicked.emit()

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

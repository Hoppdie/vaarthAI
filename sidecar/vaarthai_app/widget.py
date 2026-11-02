"""The glass pill widget + settings panel. Apple-grade dark glass, native Qt.

Real acrylic blur-behind comes from SetWindowCompositionAttribute; everything
else is painted. No web tech, no emoji glyphs — drawn icons only.
"""

import ctypes
import math
import time

from PySide6.QtCore import (Qt, QEasingCurve, QPoint, QPropertyAnimation, QRectF,
                            QTimer, Property, Signal)
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen)
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout, QWidget)

# ---------- palette ----------
TEXT_HI = QColor(255, 255, 255, 235)
TEXT_MID = QColor(255, 255, 255, 153)
TEXT_LOW = QColor(255, 255, 255, 97)
HAIRLINE = QColor(255, 255, 255, 36)
FILL = QColor(255, 255, 255, 18)
REC = QColor(255, 69, 58)
OK = QColor(48, 209, 88)
WARN = QColor(255, 214, 10)

FONT_FAMILY = "Segoe UI Variable Text"


def apply_acrylic(hwnd: int, tint: int = 0x66140A0A) -> None:
    """ACCENT_ENABLE_ACRYLICBLURBEHIND via SetWindowCompositionAttribute."""

    class ACCENT_POLICY(ctypes.Structure):
        _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                    ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]

    class WINCOMPATTRDATA(ctypes.Structure):
        _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p),
                    ("SizeOfData", ctypes.c_size_t)]

    accent = ACCENT_POLICY(4, 2, tint, 0)  # 4 = acrylic blur behind
    data = WINCOMPATTRDATA(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p),
                           ctypes.sizeof(accent))
    ctypes.windll.user32.SetWindowCompositionAttribute(int(hwnd), ctypes.byref(data))


# ---------- pieces ----------

class GlassFrame(QFrame):
    """Apple-style glass card: layered gradient, specular top bevel,
    hairline border. Sits on the window's acrylic blur-behind."""

    def __init__(self, radius: int, parent=None):
        super().__init__(parent)
        self.radius = radius
        self.glow = QColor(0, 0, 0, 0)  # optional accent ring (recording)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.setGraphicsEffect(shadow)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, self.radius, self.radius)

        # glass body: brighter at top, near-clear at bottom
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0.0, QColor(255, 255, 255, 34))
        g.setColorAt(0.45, QColor(255, 255, 255, 14))
        g.setColorAt(1.0, QColor(255, 255, 255, 8))
        p.fillPath(path, g)

        # specular bevel: bright 1px arc hugging the top inside edge
        p.save()
        p.setClipPath(path)
        bevel = QLinearGradient(r.topLeft(), QRectF(r).bottomLeft())
        bevel.setColorAt(0.0, QColor(255, 255, 255, 90))
        bevel.setColorAt(0.12, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.fillRect(QRectF(r.left(), r.top(), r.width(), r.height() * 0.5), bevel)
        p.restore()

        # hairline border + optional glow ring
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 42), 1))
        p.drawPath(path)
        if self.glow.alpha():
            p.setPen(QPen(self.glow, 1.5))
            p.drawPath(path)


class Badge(QWidget):
    """Circular mic emblem; color/glow follows state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(30, 30)
        self.state = "loading"
        self.latched = False
        self._phase = 0.0
        self._pulse = QTimer(self, timeout=self._tick)
        self._pulse.start(50)

    def _tick(self):
        self._phase += 0.05
        if self.state == "loading" or self.latched:
            self.update()

    def set_state(self, state: str):
        self.state = state
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(1, 1, 28, 28)

        if self.state == "recording":
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(255, 107, 94))
            g.setColorAt(1, REC)
            p.setBrush(g)
            p.setPen(Qt.NoPen)
        else:
            p.setBrush(FILL)
            p.setPen(QPen(HAIRLINE, 1))
        p.drawEllipse(r)

        color = {
            "recording": QColor(255, 255, 255),
            "done": OK,
            "error": WARN,
            "transcribing": TEXT_HI,
        }.get(self.state, TEXT_MID)
        if self.state == "loading":
            alpha = 110 + int(90 * math.sin(self._phase * 2.8))
            color = QColor(255, 255, 255, alpha)

        # mic glyph
        p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        cx = 15
        p.drawRoundedRect(QRectF(cx - 3, 7, 6, 9), 3, 3)
        path = QPainterPath()
        path.moveTo(cx - 6, 13.5)
        path.arcTo(QRectF(cx - 6, 8, 12, 11), 180, 180)
        p.drawPath(path)
        p.drawLine(cx, 19, cx, 22)

        # latch ring
        if self.latched:
            k = 0.5 + 0.5 * math.sin(self._phase * 3.5)
            ring = QColor(REC)
            ring.setAlphaF(0.35 + 0.55 * k)
            p.setPen(QPen(ring, 1.5))
            p.drawEllipse(QRectF(-2, -2, 34, 34))


class Waveform(QWidget):
    """9 spring-smoothed bars driven by mic RMS."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        self.setMinimumWidth(90)
        self.n = 9
        self.targets = [0.0] * self.n
        self.heights = [5.0] * self.n
        self._anim = QTimer(self, timeout=self._step)

    def set_level(self, v: float):
        mid = (self.n - 1) / 2
        now = time.monotonic()
        for i in range(self.n):
            falloff = 1 - abs(i - mid) / (mid + 1.5)
            wob = 0.75 + 0.5 * math.sin(i * 2.1 + now * 9)
            self.targets[i] = max(5, min(24, 5 + v * 20 * falloff * wob))

    def start(self):
        self._anim.start(16)

    def stop(self):
        self._anim.stop()
        self.targets = [5.0] * self.n
        self.heights = [5.0] * self.n

    def _step(self):
        for i in range(self.n):
            self.heights[i] += (self.targets[i] - self.heights[i]) * 0.35
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w, gap = 3, 3
        x0 = (self.width() - (self.n * w + (self.n - 1) * gap)) / 2
        cy = self.height() / 2
        for i, h in enumerate(self.heights):
            g = QLinearGradient(0, cy - h / 2, 0, cy + h / 2)
            g.setColorAt(0, QColor(255, 138, 128))
            g.setColorAt(1, REC)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(x0 + i * (w + gap), cy - h / 2, w, h), 1.5, 1.5)


class IconButton(QPushButton):
    """Ghost circular button with a painter-drawn icon ('dots' | 'flag')."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.active = False
        self.setStyleSheet("QPushButton{border:none;background:transparent;}")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse():
            p.setBrush(QColor(255, 255, 255, 33))
            p.setPen(Qt.NoPen)
            p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        color = REC if self.active else (TEXT_HI if self.underMouse() else TEXT_LOW)
        p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c = self.rect().center()
        if self.kind == "pen":
            x, y = c.x() - 5, c.y() + 5
            p.drawLine(x, y, x + 8, y - 8)          # shaft
            p.drawLine(x + 8, y - 8, x + 10, y - 10)  # tip
            p.drawLine(x, y, x - 1, y + 1)
        elif self.kind == "dots":
            p.setBrush(color)
            for dx in (-5, 0, 5):
                p.drawEllipse(QPoint(c.x() + dx, c.y()), 1, 1)
        elif self.kind == "flag":
            p.setBrush(color if self.active else Qt.NoBrush)
            x, y = c.x() - 4, c.y() - 6
            p.drawLine(x, y, x, y + 12)
            path = QPainterPath()
            path.moveTo(x, y)
            path.lineTo(x + 9, y + 2.5)
            path.lineTo(x, y + 5)
            path.closeSubpath()
            p.drawPath(path)


class Switch(QWidget):
    """iOS-style animated toggle."""

    toggled = Signal(bool)

    def __init__(self, checked=True, parent=None):
        super().__init__(parent)
        self.setFixedSize(36, 21)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._pos = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.OutBack)

    def get_knob(self):
        return self._pos

    def set_knob(self, v):
        self._pos = v
        self.update()

    knob = Property(float, get_knob, set_knob)

    def is_checked(self):
        return self._checked

    def set_checked(self, v: bool):
        self._checked = v
        self._anim.setEndValue(1.0 if v else 0.0)
        self._anim.start()

    def mousePressEvent(self, _):
        self.set_checked(not self._checked)
        self.toggled.emit(self._checked)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        track = QColor(OK) if self._checked else QColor(120, 120, 128, 82)
        if not self._checked:
            track.setAlpha(82)
        p.setBrush(track)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect(), 10.5, 10.5)
        x = 2 + self._pos * 15
        p.setBrush(QColor(255, 255, 255))
        p.drawEllipse(QRectF(x, 2, 17, 17))


class KeyChip(QPushButton):
    """Keycap-styled binding button."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self.listening = False
        f = QFont(FONT_FAMILY, 9)
        f.setWeight(QFont.DemiBold)
        self.setFont(f)
        self._restyle()

    def set_listening(self, v: bool):
        self.listening = v
        self._restyle()

    def _restyle(self):
        color = "#ff453a" if self.listening else "rgba(255,255,255,0.92)"
        border = "rgba(255,69,58,0.55)" if self.listening else "rgba(255,255,255,0.14)"
        self.setStyleSheet(
            "QPushButton {"
            f" color: {color}; border: 1px solid {border};"
            " border-radius: 7px; padding: 4px 12px;"
            " background: rgba(255,255,255,0.07);"
            " border-bottom: 2px solid rgba(0,0,0,0.35); }"
            " QPushButton:hover { background: rgba(255,255,255,0.13); }"
        )


# ---------- main window ----------

PILL_W, PILL_H, MARGIN = 300, 48, 10
SETTINGS_H = 216


class GlassWindow(QWidget):
    flag_clicked = Signal()
    pause_toggled = Signal()
    bind_requested = Signal()
    bind_cancelled = Signal()
    autopause_toggled = Signal(bool)
    quit_requested = Signal()
    edit_requested = Signal()

    def __init__(self):
        super().__init__()
        # WindowDoesNotAcceptFocus -> WS_EX_NOACTIVATE: clicking the widget must
        # never move focus away from the app the user is dictating into.
        self.setWindowFlags(
            Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.state = "loading"
        self.paused = False
        self.settings_open = False
        self._engine_ok = False  # set by set_ready_hint once the model loads
        self._drag_at: QPoint | None = None
        self._hotkey_label = "Right Ctrl"
        self._build()
        self._collapse()

    # ----- layout -----

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        root.setSpacing(8)

        self.pill = GlassFrame(PILL_H // 2)
        self.pill.setFixedSize(PILL_W, PILL_H)
        pl = QHBoxLayout(self.pill)
        pl.setContentsMargins(10, 0, 8, 0)
        pl.setSpacing(10)

        self.badge = Badge()
        pl.addWidget(self.badge)

        self.label = QLabel("Starting engine…")
        self.label.setFont(QFont(FONT_FAMILY, 10))
        self.label.setStyleSheet("color: rgba(255,255,255,0.60); background: transparent;")
        pl.addWidget(self.label, 1)

        self.wave = Waveform()
        self.wave.hide()
        pl.addWidget(self.wave, 1)

        self.edit_btn = IconButton("pen")
        self.edit_btn.hide()
        self.edit_btn.setToolTip("Teach: type what it should have been")
        self.edit_btn.clicked.connect(self.edit_requested.emit)
        pl.addWidget(self.edit_btn)

        self.flag_btn = IconButton("flag")
        self.flag_btn.hide()
        self.flag_btn.clicked.connect(self._on_flag)
        pl.addWidget(self.flag_btn)

        self.menu_btn = IconButton("dots")
        self.menu_btn.clicked.connect(self.toggle_settings)
        pl.addWidget(self.menu_btn)

        root.addWidget(self.pill)

        # settings panel
        self.panel = GlassFrame(18)
        self.panel.setFixedWidth(PILL_W)
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(16, 12, 16, 10)
        v.setSpacing(2)

        sec = QLabel("PUSH TO TALK")
        f = QFont(FONT_FAMILY, 7)
        f.setWeight(QFont.DemiBold)
        f.setLetterSpacing(QFont.AbsoluteSpacing, 1.0)
        sec.setFont(f)
        sec.setStyleSheet("color: rgba(255,255,255,0.38); background: transparent;")
        v.addWidget(sec)
        v.addSpacing(6)

        def row(label_text, widget):
            r = QHBoxLayout()
            lab = QLabel(label_text)
            lab.setFont(QFont(FONT_FAMILY, 10))
            lab.setStyleSheet("color: rgba(255,255,255,0.92); background: transparent;")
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

        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setCursor(Qt.PointingHandCursor)
        self.pause_btn.setFont(QFont(FONT_FAMILY, 9))
        self.pause_btn.setStyleSheet(
            "QPushButton { color: rgba(255,255,255,0.60); border: 1px solid rgba(255,255,255,0.14);"
            " border-radius: 12px; padding: 4px 14px; background: rgba(255,255,255,0.07); }"
            "QPushButton:hover { color: rgba(255,255,255,0.92); background: rgba(255,255,255,0.13); }"
        )
        self.pause_btn.clicked.connect(self.pause_toggled.emit)
        row("Dictation", self.pause_btn)

        self.quit_btn = QPushButton("Quit VaarthAI")
        self.quit_btn.setCursor(Qt.PointingHandCursor)
        self.quit_btn.setFont(QFont(FONT_FAMILY, 9))
        self.quit_btn.setStyleSheet(
            "QPushButton { color: #ff453a; border: 1px solid rgba(255,69,58,0.35);"
            " border-radius: 12px; padding: 4px 14px; background: rgba(255,69,58,0.10); }"
            "QPushButton:hover { background: rgba(255,69,58,0.22); }"
        )
        self.quit_btn.clicked.connect(self.quit_requested.emit)
        row("Close the app", self.quit_btn)

        v.addSpacing(4)
        self.hint = QLabel("Hold to talk · double-tap for hands-free")
        self.hint.setFont(QFont(FONT_FAMILY, 8))
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet(
            "color: rgba(255,255,255,0.38); background: transparent;"
            "border-top: 1px solid rgba(255,255,255,0.08); padding-top: 8px;"
        )
        v.addWidget(self.hint)

        self.panel.hide()
        root.addWidget(self.panel)
        root.addStretch(1)


    # ----- window plumbing -----

    def showEvent(self, e):
        super().showEvent(e)
        apply_acrylic(self.winId())
        if not e.spontaneous():
            self._place_bottom_center()

    def _place_bottom_center(self):
        screen = self.screen().availableGeometry()
        self.move(
            screen.center().x() - self.width() // 2,
            screen.bottom() - self.height() - 14,
        )

    def _collapse(self):
        self.setFixedSize(PILL_W + 2 * MARGIN, PILL_H + 2 * MARGIN)

    def _expand(self):
        self.setFixedSize(PILL_W + 2 * MARGIN, PILL_H + SETTINGS_H + 2 * MARGIN + 8)

    def toggle_settings(self):
        self.settings_open = not self.settings_open
        if self.settings_open:
            self._expand()
            self.panel.show()
        else:
            # closing the panel must always disarm a pending key capture
            if self.keychip.listening:
                self.keychip.set_listening(False)
                self.keychip.setText(self._hotkey_label)
                self.bind_cancelled.emit()
            self.panel.hide()
            self._collapse()

    # drag anywhere on the pill
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_at = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_at is not None:
            self.move(e.globalPosition().toPoint() - self._drag_at)

    def mouseReleaseEvent(self, _):
        self._drag_at = None

    # ----- state API (wired to Controller signals) -----

    def set_hotkey_label(self, label: str):
        self._hotkey_label = label
        self.keychip.setText(label)
        self.keychip.set_listening(False)
        if self.state == "idle":
            self._idle_text()

    def _idle_text(self):
        self.label.setText("Paused" if self.paused else f"Hold {self._hotkey_label} to talk")

    def set_state(self, state: str):
        self.state = state
        self.badge.set_state(state)
        recording = state == "recording"
        self.wave.setVisible(recording)
        self.label.setVisible(not recording)
        if recording:
            self.wave.start()
        else:
            self.wave.stop()
        if state == "idle":
            self._idle_text()
            # result text is drawn bright; reset even if _after_result was skipped
            self.label.setStyleSheet("color: rgba(255,255,255,0.60); background: transparent;")
            self.flag_btn.hide()
            self.flag_btn.active = False
        elif state == "loading":
            self.label.setText("Starting engine…")
        elif state == "transcribing":
            self.label.setText("Transcribing…")
        glow = QColor(REC)
        glow.setAlpha(120 if recording else 0)
        self.pill.glow = glow
        self.pill.update()
        self.setWindowOpacity(0.55 if self.paused and state == "idle" else 1.0)

    def show_result(self, text: str, confidence: float):
        shown = text if text else "…"
        fm = QFontMetrics(self.label.font())
        self.label.setText(fm.elidedText(shown, Qt.ElideRight, 190))
        self.label.setStyleSheet("color: rgba(255,255,255,0.92); background: transparent;")
        if text:
            self.flag_btn.show()
        linger = 4000 if 0 <= confidence < 0.6 else 1600
        QTimer.singleShot(linger, self._after_result)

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
        self.hint.setText(f"{model} on {device} · hold = talk · double-tap = hands-free")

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

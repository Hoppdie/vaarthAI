"""Small painted controls for the glass UI: badge, waveform, icon buttons,
switch, keycap. These are fills inside a glass surface, never glass themselves.
"""

import math
import time

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer,
                            Property, Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from .glass import FONT_FAMILY, RADIUS_SURFACE

# ---------- palette ----------
# Foreground alphas are contrast floors over the glass tiers (glass.TIER_FILL),
# worst case white backdrop: MID 0.80 holds 4.5:1 text, LOW 0.62 holds 3:1 icons.
TEXT_HI = QColor(255, 255, 255, 235)
TEXT_MID = QColor(255, 255, 255, 204)
TEXT_LOW = QColor(255, 255, 255, 158)
HAIRLINE = QColor(255, 255, 255, 36)
FILL = QColor(255, 255, 255, 18)
REC = QColor(255, 69, 58)
OK = QColor(48, 209, 88)
WARN = QColor(255, 214, 10)


class Badge(QWidget):
    """Circular mic emblem; color/glow follows state."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # 34px box for a 30px badge: the hands-free ring is drawn 2px outside
        # the badge and was clipped to broken arcs in a 30px box
        self.setFixedSize(34, 34)
        self.state = "loading"
        self.latched = False
        self._phase = 0.0
        self._pulse = QTimer(self, timeout=self._tick)
        self._pulse.start(50)

    def _tick(self):
        self._phase += 0.05
        if self.state in ("loading", "transcribing") or self.latched:
            self.update()

    def set_state(self, state: str):
        self.state = state
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(2, 2)  # badge geometry below is in 30px space; ring uses the margin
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

        # transcribing: a quarter-arc orbiting the badge, so "working" reads
        # at a glance without a separate spinner widget
        if self.state == "transcribing":
            p.setPen(QPen(TEXT_HI, 1.6, Qt.SolidLine, Qt.RoundCap))
            start = int(-self._phase * 360 * 16 * 1.6) % (360 * 16)
            p.drawArc(QRectF(2, 2, 26, 26), start, 90 * 16)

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
    """Ghost circular button with a painter-drawn icon ('dots' | 'flag' | 'pen')."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.active = False
        self.accent = REC  # colour while active (WARN for the low-confidence nudge)
        self.setStyleSheet("QPushButton{border:none;background:transparent;}")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.underMouse() or self.active:
            tint = QColor(self.accent if self.active else QColor(255, 255, 255))
            tint.setAlpha(46 if self.active else 33)
            p.setBrush(tint)
            p.setPen(Qt.NoPen)
            p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        color = self.accent if self.active else (TEXT_HI if self.underMouse() else TEXT_LOW)
        p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c = self.rect().center()
        if self.kind == "pen":
            # pencil at 45°: outlined body, pointed nib, eraser band
            p.save()
            p.translate(c.x() + 0.5, c.y() + 0.5)
            p.rotate(-45)
            body = QPainterPath()
            body.moveTo(-8, 0)          # nib point
            body.lineTo(-4.5, -2.6)
            body.lineTo(6.5, -2.6)
            body.lineTo(6.5, 2.6)
            body.lineTo(-4.5, 2.6)
            body.closeSubpath()
            p.setPen(QPen(color, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(body)
            p.drawLine(QPointF(-4.5, -2.6), QPointF(-4.5, 2.6))  # where the wood meets the nib
            p.drawLine(QPointF(4, -2.6), QPointF(4, 2.6))        # eraser band
            p.restore()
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
            # concentric with the panel: surface radius minus its 16px padding
            f" border-radius: {RADIUS_SURFACE - 16}px; padding: 4px 12px;"
            " background: rgba(255,255,255,0.07);"
            " border-bottom: 2px solid rgba(0,0,0,0.35); }"
            " QPushButton:hover { background: rgba(255,255,255,0.13); }"
        )



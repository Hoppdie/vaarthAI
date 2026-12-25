"""Painted status indicators: the microphone badge and the live waveform."""

import math
import time

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGradient, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QWidget

from .controls import TEXT_HI, TEXT_MID, TEXT_LOW, HAIRLINE, FILL, REC, OK, WARN, white
from .motion import BLEND, FADE_IN, FADE_OUT, Eased, EasedColor, animations_enabled, clock, lerp, mix, ramp


class Badge(QWidget):
    """Circular mic emblem; colours blend and rings fade as the state changes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # 34px box for a 30px badge: the hands-free ring is drawn 2px outside
        # the badge and was clipped to broken arcs in a 30px box
        self.setFixedSize(34, 34)
        self.state = "loading"
        self._phase = 0.0
        self._red = Eased(self, self.update)               # recording fill
        self._glyph = EasedColor(self, self.update, TEXT_MID)
        self._pulse = Eased(self, self.update, 1.0)        # loading: breathing glyph
        self._arc = Eased(self, self.update)               # transcribing: orbiting arc
        self._ring = Eased(self, self.update)              # hands-free: outer ring
        self._asleep = Eased(self, self.update)            # paused: emblem steps back

    @property
    def latched(self) -> bool:
        return self._ring.target == 1.0

    @latched.setter
    def latched(self, on: bool) -> None:
        self._ring.to(1.0 if on else 0.0, BLEND, self._sync)
        self._sync()

    def set_asleep(self, on: bool) -> None:
        self._asleep.to(1.0 if on else 0.0, BLEND)

    def set_state(self, state: str):
        self.state = state
        self._red.to(1.0 if state == "recording" else 0.0, BLEND)
        self._pulse.to(1.0 if state == "loading" else 0.0, BLEND, self._sync)
        self._arc.to(1.0 if state in ("transcribing", "writing") else 0.0, BLEND, self._sync)
        self._glyph.to({
            "recording": QColor(255, 255, 255),
            "done": OK,
            "error": WARN,
            "transcribing": TEXT_HI,
            "writing": TEXT_HI,
        }.get(state, TEXT_MID))
        self._sync()

    def _sync(self) -> None:
        """Keep the clock only while something turns or breathes, or fades out."""
        busy = any(v.target or v.value for v in (self._pulse, self._arc, self._ring))
        if busy and self.isVisible() and animations_enabled():
            clock.loop(self, self._turn)
        else:
            clock.unloop(self)

    def _turn(self, dt: float) -> None:
        self._phase += dt
        self.update()

    def showEvent(self, e):
        super().showEvent(e)
        self._sync()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(2, 2)  # badge geometry below is in 30px space; ring uses the margin
        r = QRectF(1, 1, 28, 28)

        red, asleep = self._red.value, self._asleep.value
        if red < 1:
            p.setBrush(white(FILL.alpha() * (1 - red) * (1 - asleep)))
            p.setPen(QPen(white(HAIRLINE.alpha() * (1 - red)), 1))
            p.drawEllipse(r)
        if red:
            g = QLinearGradient(r.topLeft(), r.bottomRight())
            g.setColorAt(0, QColor(255, 107, 94))
            g.setColorAt(1, REC)
            p.setOpacity(red)
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawEllipse(r)
            p.setOpacity(1)

        color = mix(self._glyph.value, TEXT_LOW, asleep)
        if self._pulse.value:
            color = mix(color, white(110 + 90 * math.sin(self._phase * 2.8)), self._pulse.value)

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
        if self._arc.value:
            p.setPen(QPen(white(TEXT_HI.alpha() * self._arc.value), 1.6, Qt.SolidLine, Qt.RoundCap))
            start = int(-self._phase * 360 * 16 * 1.6) % (360 * 16)
            p.drawArc(QRectF(2, 2, 26, 26), start, 90 * 16)

        # latch ring
        if self._ring.value:
            k = 0.5 + 0.5 * math.sin(self._phase * 3.5)
            ring = QColor(REC)
            ring.setAlphaF((0.35 + 0.55 * k) * self._ring.value)
            p.setPen(QPen(ring, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(-1.25, -1.25, 32.5, 32.5))


class Waveform(QWidget):
    """9 spring-smoothed bars driven by mic RMS. They open out of a row of dots
    from the centre, and close back into it."""

    BAR, GAP, DOT = 3, 3, 3.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(26)
        self.setMinimumWidth(90)
        self.n = 9
        self.targets = [0.0] * self.n
        self.heights = [5.0] * self.n
        self._on = Eased(self, self._refresh)
        self.hide()

    def set_level(self, v: float):
        mid = (self.n - 1) / 2
        now = time.monotonic()
        for i in range(self.n):
            falloff = 1 - abs(i - mid) / (mid + 1.5)
            wob = 0.75 + 0.5 * math.sin(i * 2.1 + now * 9)
            self.targets[i] = max(5, min(24, 5 + v * 20 * falloff * wob))

    def start(self):
        self.show()
        self._on.to(1.0, FADE_IN * 1.4)
        clock.loop(self, self._step)

    def stop(self):
        self.targets = [5.0] * self.n
        self._on.to(0.0, FADE_OUT * 1.4, self._gone)

    def _gone(self):
        clock.unloop(self)
        self.heights = [5.0] * self.n
        self.hide()

    def showEvent(self, e):
        super().showEvent(e)
        if self._on.target:
            clock.loop(self, self._step)

    def _x0(self) -> float:
        return (self.width() - (self.n * self.BAR + (self.n - 1) * self.GAP)) / 2

    def _refresh(self):
        x = int(self._x0()) - 1
        self.update(x, 0, self.width() - 2 * x, self.height())

    def _step(self, dt: float):
        k = 1 - 0.65 ** (dt * 62.5)     # 35 % per 16 ms, whatever the frame rate
        for i in range(self.n):
            self.heights[i] += (self.targets[i] - self.heights[i]) * k
        self._refresh()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        g = QLinearGradient(0, 0, 0, 1)
        g.setCoordinateMode(QGradient.ObjectMode)    # spans each bar, one brush for all
        g.setColorAt(0, QColor(255, 226, 222))    # 3:1 over white; badge and ring carry the red
        g.setColorAt(1, QColor(255, 186, 179))
        p.setBrush(g)
        x0, cy, mid = self._x0(), self.height() / 2, (self.n - 1) / 2
        for i, h in enumerate(self.heights):
            late = 0.4 * abs(i - mid) / mid
            on = ramp(self._on.value, late, late + 0.6)
            if on:
                h = lerp(self.DOT, h, on)
                p.setOpacity(on)
                p.drawRoundedRect(QRectF(x0 + i * (self.BAR + self.GAP), cy - h / 2, self.BAR, h), 1.5, 1.5)


class ModeTag(QLabel):
    """Small "Prompt" label on the pill while a dictation will become a prompt."""

    def __init__(self, parent=None):
        super().__init__("Prompt", parent)
        from .glass import FONT_FAMILY

        self.setFont(QFont(FONT_FAMILY, 8, QFont.DemiBold))
        self.setStyleSheet("QLabel { color: rgba(255,255,255,0.95); background: rgba(255,255,255,0.16);"
                           " border-radius: 8px; padding: 1px 7px; }")
        self.setFixedHeight(18)
        self.setAlignment(Qt.AlignCenter)
        self.setAccessibleName("This dictation becomes a prompt")
        self.setToolTip("Prompt mode: what you say becomes a prompt for an AI coding tool")
        self.hide()

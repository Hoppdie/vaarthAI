"""Small painted controls for the glass UI: badge, waveform, label, buttons,
switch, keycap. These are fills inside a glass surface, never glass themselves.

Every control paints from eased values (motion.py) and repaints only itself.
Hover lifts the light, press sinks the shape by a pixel; nothing bounces.
"""

import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGradient, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QPushButton, QWidget

from .glass import FONT_FAMILY, RADIUS_SURFACE
from .motion import (BLEND, FADE_IN, FADE_OUT, HOVER_IN, HOVER_OUT, SLIDE, Eased, EasedColor,
                     Feedback, TextFade, animations_enabled, clock, lerp, mix, ramp)

# ---------- palette ----------
# Foreground alphas are contrast floors over the glass tiers (glass.TIER_FILL),
# worst case white backdrop, sheen included: MID 0.86 holds 4.5:1 text, LOW 0.62
# holds 3:1 icons, OUTLINE holds 3:1 for the edge of a control.
TEXT_HI = QColor(255, 255, 255, 235)
TEXT_MID = QColor(255, 255, 255, 220)
TEXT_LOW = QColor(255, 255, 255, 158)
OUTLINE = QColor(255, 255, 255, 118)
HAIRLINE = QColor(255, 255, 255, 36)
FILL = QColor(255, 255, 255, 18)
REC = QColor(255, 69, 58)
OK = QColor(48, 209, 88)
WARN = QColor(255, 214, 10)
FOCUS = QColor(255, 255, 255, 190)   # keyboard focus ring


def white(alpha: float) -> QColor:
    """White at an alpha of 0-255."""
    return QColor(255, 255, 255, max(0, min(255, round(alpha))))


class FadeLabel(QLabel):
    """One line of status text: cross-fades on change, elides to the space it has."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.PlainText)      # a transcript may contain "<"
        self._concealed = False
        self._fade = TextFade(self, self._refresh, text, TEXT_MID)
        self._lift = Eased(self, self._refresh)

    def _refresh(self) -> None:
        h = self.fontMetrics().height()
        self.update(0, (self.height() - h) // 2 - 1, self.width(), h + 2)

    def setText(self, text: str) -> None:
        super().setText(text)
        if not self._concealed:
            self._fade.show(text)

    def set_color(self, color: QColor) -> None:
        self._fade.set_color(color)

    def conceal(self, on: bool) -> None:
        """Fade the text away (and back) without losing it: the waveform's turn."""
        if on != self._concealed:
            self._concealed = on
            self._fade.show("" if on else self.text())

    def lift(self, on: bool) -> None:
        """Brighten under the pointer, so the light behind never costs contrast."""
        self._lift.to(1.0 if on else 0.0, HOVER_IN if on else HOVER_OUT)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setFont(self.font())
        self._fade.paint(p, self.rect(), Qt.AlignLeft | Qt.AlignVCenter, TEXT_HI, self._lift.value)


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
        self._arc.to(1.0 if state == "transcribing" else 0.0, BLEND, self._sync)
        self._glyph.to({
            "recording": QColor(255, 255, 255),
            "done": OK,
            "error": WARN,
            "transcribing": TEXT_HI,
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


class IconButton(QPushButton):
    """Ghost circular button with a painter-drawn icon ('dots' | 'flag' | 'pen')."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setFlat(True)
        self.accent = REC  # colour while active (WARN for the low-confidence nudge)
        self.feedback = Feedback(self)
        self._active = Eased(self, self.update)
        self._there = Eased(self, self.update, 1.0)

    @property
    def active(self) -> bool:
        return self._active.target == 1.0

    @active.setter
    def active(self, on: bool) -> None:
        self._active.to(1.0 if on else 0.0, BLEND)

    def reveal(self, on: bool) -> None:
        """Fade in or out; on its way out it takes no clicks, then no space."""
        self.setAttribute(Qt.WA_TransparentForMouseEvents, not on)
        if on:
            if self.isHidden():
                self._there.jump(0.0)
                self.show()
            self._there.to(1.0, FADE_IN)
        else:
            self._there.to(0.0, FADE_OUT, self.hide)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self._there.value)
        hover, press, active = (self.feedback.hover.value, self.feedback.press.value, self._active.value)
        if press:
            p.translate(13, 13)
            p.scale(1 - 0.08 * press, 1 - 0.08 * press)
            p.translate(-13, -13)
        accent = QColor(self.accent)
        accent.setAlpha(round(46 + 16 * hover + 16 * press))
        tint = mix(white(33 * hover + 22 * press), accent, active)
        if tint.alpha():
            p.setBrush(tint)
            p.setPen(Qt.NoPen)
            p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        if self.feedback.focus.value:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(white(FOCUS.alpha() * self.feedback.focus.value), 1.5))
            p.drawEllipse(QRectF(1, 1, 24, 24))
        color = mix(mix(TEXT_LOW, TEXT_HI, hover), self.accent, active)
        p.setPen(QPen(color, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c = self.rect().center()
        if self.kind == "pen":
            # pencil at 45°: outlined body, pointed nib, eraser band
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
        elif self.kind == "dots":
            p.setBrush(color)
            for dx in (-5, 0, 5):
                p.drawEllipse(QPoint(c.x() + dx, c.y()), 1, 1)
        elif self.kind == "flag":
            fill = QColor(color)
            fill.setAlphaF(color.alphaF() * active)
            p.setBrush(fill)
            x, y = c.x() - 4, c.y() - 6
            p.drawLine(x, y, x, y + 12)
            path = QPainterPath()
            path.moveTo(x, y)
            path.lineTo(x + 9, y + 2.5)
            path.lineTo(x, y + 5)
            path.closeSubpath()
            p.drawPath(path)


class Switch(QWidget):
    """Toggle: the knob slides, the track colour follows it, and holding
    stretches the knob towards the middle."""

    toggled = Signal(bool)

    def __init__(self, checked=True, parent=None):
        super().__init__(parent)
        self.setFixedSize(36, 21)
        self.setCursor(Qt.PointingHandCursor)
        self._checked = checked
        self._knob = Eased(self, self.update, 1.0 if checked else 0.0)
        self.feedback = Feedback(self)

    @property
    def knob(self) -> float:
        return self._knob.value

    def is_checked(self):
        return self._checked

    def set_checked(self, v: bool):
        self._checked = v
        self._knob.to(1.0 if v else 0.0, SLIDE)

    def mousePressEvent(self, e):
        e.accept()      # don't let the host start a drag

    def mouseReleaseEvent(self, e):
        # on release, like every other button: sliding off the switch cancels
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.set_checked(not self._checked)
            self.toggled.emit(self._checked)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        k, hover = self._knob.value, self.feedback.hover.value
        p.setPen(Qt.NoPen)
        p.setBrush(mix(QColor(120, 120, 128, 82), OK, k))
        p.drawRoundedRect(self.rect(), 10.5, 10.5)
        if hover:
            p.setBrush(white(26 * hover))
            p.drawRoundedRect(self.rect(), 10.5, 10.5)
        if k < 1:       # off, the grey track alone is too close to the glass
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(white(OUTLINE.alpha() * (1 - k)), 1))
            p.drawRoundedRect(QRectF(0.5, 0.5, 35, 20), 10, 10)
            p.setPen(Qt.NoPen)
        w = 17 + 3 * self.feedback.press.value
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(QRectF(2 + k * (32 - w), 2, w, 17), 8.5, 8.5)
        if self.feedback.focus.value:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(white(FOCUS.alpha() * self.feedback.focus.value), 1.5))
            p.drawRoundedRect(QRectF(0.75, 0.75, 34.5, 19.5), 9.75, 9.75)


class _TextButton(QPushButton):
    """Painted push button whose label cross-fades and whose width eases to
    fit it, right edge fixed. The layout moves once, not on every frame."""

    PAD, HEIGHT = 14, 26

    def __init__(self, text: str, color: QColor, parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        self._words = TextFade(self, self.update, text, color)
        self._wide = Eased(self, self.update, eps=0.3)
        self.feedback = Feedback(self)
        self.setFont(QFont(FONT_FAMILY, 9))

    def _fit(self, text: str) -> int:
        return QFontMetrics(self.font()).horizontalAdvance(text) + 2 * self.PAD + 2

    def setFont(self, font: QFont) -> None:
        super().setFont(font)
        self._wide.jump(self._fit(self.text()))

    def setText(self, text: str) -> None:
        if text == self.text():
            return
        super().setText(text)
        self._words.show(text)
        self._wide.to(self._fit(text), SLIDE, self.updateGeometry)
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        return QSize(math.ceil(max(self._wide.value, self._wide.target)), self.HEIGHT)

    minimumSizeHint = sizeHint

    def _shape(self) -> QRectF:
        w = min(self._wide.value, self.width())
        return QRectF(self.width() - w, 0, w, self.height())


class CapsuleButton(_TextButton):
    def __init__(self, text: str, danger: bool = False, parent=None):
        self._tint = QColor(REC) if danger else QColor(255, 255, 255)
        super().__init__(text, QColor(255, 105, 97) if danger else TEXT_HI, parent)
        # fill at rest, added by hover, added by press, border (alpha 0-1)
        self._alphas = (0.14, 0.10, 0.08, 0.30) if danger else (0.10, 0.08, 0.08, 0.14)
        self.setFixedHeight(self.HEIGHT)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover, press = self.feedback.hover.value, self.feedback.press.value
        rest, lift, sink, edge = self._alphas
        d = 0.5 + press
        r = self._shape().adjusted(d, d, -d, -d)
        fill, line = QColor(self._tint), QColor(self._tint)
        fill.setAlphaF(rest + lift * hover + sink * press)
        line.setAlphaF(edge + 0.10 * hover)
        p.setBrush(fill)
        p.setPen(QPen(mix(line, FOCUS, self.feedback.focus.value), 1))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setFont(self.font())
        self._words.paint(p, self._shape().toRect(), Qt.AlignCenter)


class KeyChip(_TextButton):
    """Keycap-styled binding button. Pressing it travels like a key."""

    PAD, HEIGHT = 12, 27
    LISTENING = QColor(255, 69, 58)
    RADIUS = RADIUS_SURFACE - 16       # concentric with the panel: surface radius minus its padding

    def __init__(self, text, parent=None):
        super().__init__(text, TEXT_HI, parent)
        self.listening = False
        f = QFont(FONT_FAMILY, 9)
        f.setWeight(QFont.DemiBold)
        self.setFont(f)
        self._heat = Eased(self, self.update)

    def set_listening(self, v: bool):
        self.listening = v
        self._heat.to(1.0 if v else 0.0, BLEND)
        self._words.set_color(self.LISTENING if v else TEXT_HI)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover, press = self.feedback.hover.value, self.feedback.press.value
        base = self._shape()
        travel = 1.2 * press
        cap = base.adjusted(0.5, 0.5 + travel, -0.5, -2.0 + travel)
        cap_path, edge = QPainterPath(), QPainterPath()
        cap_path.addRoundedRect(cap, self.RADIUS, self.RADIUS)
        edge.addRoundedRect(base.adjusted(0.5, 6, -0.5, 0), self.RADIUS, self.RADIUS)
        p.fillPath(edge.subtracted(cap_path), QColor(0, 0, 0, 89))     # the key's front face
        p.setBrush(white(18 + 15 * hover + 12 * press))
        line = mix(white(36 + 20 * hover), QColor(255, 69, 58, 140), self._heat.value)
        p.setPen(QPen(mix(line, FOCUS, self.feedback.focus.value), 1))
        p.drawPath(cap_path)
        p.setFont(self.font())
        self._words.paint(p, cap.toRect(), Qt.AlignCenter)

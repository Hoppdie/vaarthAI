"""Buttons, switch, key capture and segmented choice for the full window.

Hand-painted like controls.py, but built on Qt's own button classes, so each
one can be focused, works from the keyboard, and reports a role, name and state
to screen readers. The controls on the pill need none of that: it never takes focus.
"""

from PySide6.QtCore import (QEasingCurve, QEvent, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QPushButton, QRadioButton, QSizePolicy, QWidget

from . import icons
from .style import (CARD, DANGER, EDGE, FIELD, GOOD, HOVER, LIVE, RADIUS_CONTROL, SIDE, SMALL, TEXT, TEXT_2,
                    TEXT_3, animations_on, font, mix)

_KEEPS_RING = (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason)


class Hover:
    """Mixin: a short hover fade, a focus ring for keyboard focus, Enter to press."""

    def _start_hover(self) -> None:
        self.glow = 0.0
        self.ring = False
        self._fade = QVariantAnimation(self, duration=130, easingCurve=QEasingCurve.OutCubic)
        self._fade.valueChanged.connect(self._set_glow)
        self.setCursor(Qt.PointingHandCursor)

    def _set_glow(self, v) -> None:
        self.glow = float(v)
        self.update()

    def _fade_to(self, end: float) -> None:
        self._fade.stop()
        if not animations_on():
            self._set_glow(end)
            return
        self._fade.setStartValue(self.glow)
        self._fade.setEndValue(end)
        self._fade.start()

    def enterEvent(self, e):
        super().enterEvent(e)
        self._fade_to(1.0)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._fade_to(0.0)

    def focusInEvent(self, e):
        if e.reason() not in _KEEPS_RING:
            self.ring = e.reason() != Qt.MouseFocusReason
        super().focusInEvent(e)

    def keyPressEvent(self, e):
        # Qt presses buttons with Space only, unless they sit in a dialog
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not e.isAutoRepeat():
            self.click()
        else:
            super().keyPressEvent(e)

    def paint_ring(self, p: QPainter, r: QRectF, radius: float) -> QRectF:
        """Draw the focus ring just inside r; returns what is left for the fill."""
        if not (self.ring and self.hasFocus()):
            return r
        p.setPen(QPen(TEXT, 2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(1, 1, -1, -1), radius, radius)
        return r.adjusted(4, 4, -4, -4)


def _white(alpha: float) -> QColor:
    return QColor(255, 255, 255, round(alpha * 255))


def _red(alpha: float) -> QColor:
    c = QColor(LIVE)
    c.setAlphaF(alpha)
    return c


# kind: text, resting fill, hover fill, border
_KINDS = {
    "primary": (SIDE, QColor(236, 236, 242), QColor(255, 255, 255), _white(0)),
    "plain": (TEXT, _white(0.07), _white(0.14), _white(0.14)),
    "danger": (DANGER, _red(0.12), _red(0.24), _red(0.34)),
    "quiet": (TEXT, _white(0), _white(0.09), _white(0)),
}


class Button(Hover, QPushButton):
    """Text button with an optional icon. kind: primary | plain | danger | quiet."""

    def __init__(self, text: str, kind: str = "plain", icon: str = "", parent=None):
        super().__init__(text, parent)
        self.kind, self.icon_name = kind, icon
        self._start_hover()
        self.setFont(font(weight=QFont.Medium))
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def set_icon(self, name: str) -> None:
        self.icon_name = name
        self.update()

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(self.font())
        pad = 9 if self.kind == "quiet" else 15
        w = fm.horizontalAdvance(self.text()) + 2 * pad + (24 if self.icon_name else 0)
        return QSize(round(w + 0.5), round(max(34.0, fm.height() + 14)))

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        color, rest, hover, border = _KINDS[self.kind]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.42)
        r = self.paint_ring(p, QRectF(self.rect()), RADIUS_CONTROL + 1).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(border, 1) if border.alpha() else Qt.NoPen)
        p.setBrush(mix(rest, hover, 1.0 if self.isDown() else self.glow))
        p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)

        fm = QFontMetricsF(self.font())
        text_w = fm.horizontalAdvance(self.text())
        x = (self.width() - text_w - (24 if self.icon_name else 0)) / 2
        if self.icon_name:
            icons.draw(p, self.icon_name, QRectF(x, self.height() / 2 - 8, 16, 16), color)
            x += 24
        p.setPen(color)
        p.setFont(self.font())
        p.drawText(QRectF(x, 0, text_w + 4, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class ToolButton(Hover, QPushButton):
    """Icon-only button. Its name is the tooltip and what a screen reader says."""

    def __init__(self, icon: str, name: str, parent=None):
        super().__init__(parent)
        self.icon_name = icon
        self._start_hover()
        self.setFixedSize(34, 34)
        self.set_name(name)

    def set_name(self, name: str) -> None:
        self.setAccessibleName(name)
        self.setToolTip(name)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.42)
        r = self.paint_ring(p, QRectF(self.rect()), RADIUS_CONTROL + 1)
        p.setPen(Qt.NoPen)
        p.setBrush(_white(0.12 * self.glow))
        p.drawRoundedRect(r, RADIUS_CONTROL, RADIUS_CONTROL)
        icons.draw(p, self.icon_name, QRectF(8, 8, 18, 18), mix(TEXT_2, TEXT, self.glow))


class Toggle(Hover, QCheckBox):
    """The pill's switch, as a real check box."""

    INSET = 4  # room for the ring; rows subtract it so the track lines up with other controls

    def __init__(self, name: str, checked: bool = False, parent=None):
        super().__init__(parent)
        self._start_hover()
        self.setAccessibleName(name)
        self.setFixedSize(36 + 2 * self.INSET, 21 + 2 * self.INSET)
        self._knob = 1.0 if checked else 0.0
        self.setChecked(checked)
        self._slide = QVariantAnimation(self, duration=160, easingCurve=QEasingCurve.OutCubic)
        self._slide.valueChanged.connect(self._set_knob)
        self.toggled.connect(self._glide)

    def _set_knob(self, v) -> None:
        self._knob = float(v)
        self.update()

    def _glide(self, on: bool) -> None:
        self._slide.stop()
        end = 1.0 if on else 0.0
        if not (self.isVisible() and animations_on()):
            self._set_knob(end)
            return
        self._slide.setStartValue(self._knob)
        self._slide.setEndValue(end)
        self._slide.start()

    def show_checked(self, on: bool) -> None:
        """Reflect a value changed elsewhere, without announcing it as a click."""
        if on != self.isChecked():
            self.blockSignals(True)
            self.setChecked(on)
            self.blockSignals(False)
            self._glide(on)

    def hitButton(self, _pos) -> bool:
        return True

    def track(self) -> QRectF:
        return QRectF(self.INSET, self.INSET, 36, 21)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.42)
        if self.ring and self.hasFocus():
            p.setPen(QPen(TEXT, 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 13.5, 13.5)
        track = self.track()
        p.setBrush(mix(mix(FIELD, HOVER, self.glow), GOOD, self._knob))
        # off is an outline, on is a fill: the state never rests on colour alone
        p.setPen(QPen(mix(EDGE, GOOD, self._knob), 1.5))
        p.drawRoundedRect(track.adjusted(0.75, 0.75, -0.75, -0.75), 9.75, 9.75)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(TEXT_2, QColor(255, 255, 255), self._knob))
        size = 13 + 3 * self._knob
        cx = track.x() + 10.5 + self._knob * 15
        p.drawEllipse(QPointF(cx, track.center().y()), size / 2, size / 2)


class TickBox(Hover, QCheckBox):
    """Check box with a wrapping-free label, for dialogs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._start_hover()
        self.setFont(font())

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(self.font())
        return QSize(round(fm.horizontalAdvance(self.text())) + 42, round(max(32.0, fm.height() + 12)))

    minimumSizeHint = sizeHint

    def hitButton(self, _pos) -> bool:
        return True

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.paint_ring(p, QRectF(self.rect()), RADIUS_CONTROL)
        box = QRectF(6, self.height() / 2 - 9, 18, 18).adjusted(0.75, 0.75, -0.75, -0.75)
        on = self.isChecked()
        p.setPen(QPen(TEXT if on else EDGE, 1.5))
        p.setBrush(TEXT if on else mix(FIELD, HOVER, self.glow))
        p.drawRoundedRect(box, 5, 5)
        if on:
            icons.draw(p, "check", box.adjusted(2, 2, -2, -2), SIDE, 2.6)
        p.setPen(TEXT)
        p.setFont(self.font())
        p.drawText(QRectF(34, 0, self.width() - 34, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class KeyCapture(Hover, QPushButton):
    """Shows the dictation key; press it, then press the new key."""

    capture_started = Signal()
    capture_cancelled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._start_hover()
        self.listening = False
        self._swallow = QTimer(self, singleShot=True, interval=700)
        self._label = ""
        self.setFont(font(weight=QFont.DemiBold))
        self.setFixedHeight(36)
        self.clicked.connect(self._on_click)
        self.set_label("Right Ctrl")

    def set_label(self, label: str) -> None:
        # The global hook sees the key before Qt does, so its press and release
        # still arrive here. Ignore them, or Space would start listening again.
        if self.listening:
            self._swallow.start()
        self.listening = False
        self._label = label
        self.setText(label)
        self.setAccessibleName(f"Shortcut: {label}. Press to change it")
        self.updateGeometry()
        self.update()

    def _on_click(self) -> None:
        if self.listening:
            self.cancel()
            return
        self.listening = True
        self.setText("Press a key…")
        self.setAccessibleName("Press a key or a combination. Escape cancels")
        self.updateGeometry()
        self.update()
        self.capture_started.emit()

    def cancel(self) -> None:
        if self.listening:
            self.set_label(self._label)
            self._swallow.stop()
            self.capture_cancelled.emit()

    def event(self, e):
        kind = e.type()
        if kind in (QEvent.KeyPress, QEvent.KeyRelease, QEvent.ShortcutOverride) and (
                self.listening or self._swallow.isActive()):
            if kind == QEvent.KeyPress and e.key() == Qt.Key_Escape:
                self.cancel()
            elif not self.listening:
                if kind == QEvent.KeyRelease and not e.isAutoRepeat():
                    self._swallow.stop()
                else:
                    self._swallow.start()  # still held down
            e.accept()
            return True
        return super().event(e)

    def focusOutEvent(self, e):
        self._swallow.stop()
        self.cancel()
        super().focusOutEvent(e)

    def sizeHint(self) -> QSize:
        return QSize(round(QFontMetricsF(self.font()).horizontalAdvance(self.text())) + 34, 36)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        r = self.paint_ring(p, QRectF(self.rect()), RADIUS_CONTROL + 1)
        paint_keycap(p, r, self.text(), self.font(), DANGER if self.listening else TEXT,
                     LIVE if self.listening else EDGE, self.glow)


def paint_keycap(p: QPainter, r: QRectF, text: str, f: QFont, color: QColor, edge: QColor, glow: float = 0.0) -> None:
    """A key: outlined cap with a thicker front edge, as in the pill's settings."""
    p.setRenderHint(QPainter.Antialiasing)
    r = r.adjusted(0.5, 0.5, -0.5, -0.5)
    p.setPen(Qt.NoPen)
    p.setBrush(edge)
    p.drawRoundedRect(r, 7, 7)
    p.setBrush(mix(QColor(44, 44, 53), QColor(58, 58, 69), glow))
    p.drawRoundedRect(r.adjusted(1, 1, -1, -3), 6, 6)
    p.setPen(color)
    p.setFont(f)
    p.drawText(r.adjusted(0, 0, 0, -2), Qt.AlignCenter, text)


class Keycap(QWidget):
    """A key name inside instructions; not interactive."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setFont(font(SMALL, QFont.DemiBold))
        self.set_text(text)

    def set_text(self, text: str) -> None:
        self._text = text
        fm = QFontMetricsF(self.font())
        self.setFixedSize(round(max(28.0, fm.horizontalAdvance(text) + 18)), round(fm.height() + 10))
        self.update()

    def paintEvent(self, _):
        paint_keycap(QPainter(self), QRectF(self.rect()), self._text, self.font(), TEXT, EDGE)


class _Segment(Hover, QRadioButton):
    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self._start_hover()
        self.setFont(font(weight=QFont.Medium))
        self.toggled.connect(self.update)

    def sizeHint(self) -> QSize:
        fm = QFontMetricsF(self.font())
        return QSize(round(fm.horizontalAdvance(self.text())) + 28, round(max(30.0, fm.height() + 11)))

    minimumSizeHint = sizeHint

    def hitButton(self, _pos) -> bool:
        return True

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.paint_ring(p, QRectF(self.rect()), 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(72, 72, 86) if self.isChecked() else _white(0.07 * self.glow))
        p.drawRoundedRect(r, 6, 6)
        p.setPen(TEXT if self.isChecked() else mix(TEXT_3, TEXT, self.glow))
        p.setFont(self.font())
        p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.text())


class Segmented(QWidget):
    """Two or three views of one page. Arrow keys move between them."""

    changed = Signal(str)

    def __init__(self, name: str, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self.setAccessibleName(name)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(2)
        self._segments: dict[str, _Segment] = {}
        for key, label in options:
            s = _Segment(label)
            s.toggled.connect(lambda on, k=key: on and self.changed.emit(k))
            row.addWidget(s)
            self._segments[key] = s
        next(iter(self._segments.values())).setChecked(True)

    def current(self) -> str:
        return next(k for k, s in self._segments.items() if s.isChecked())

    def select(self, key: str) -> None:
        self._segments[key].setChecked(True)

    def set_label(self, key: str, label: str) -> None:
        self._segments[key].setText(label)
        self._segments[key].updateGeometry()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(CARD)
        p.drawRoundedRect(QRectF(self.rect()), 9, 9)

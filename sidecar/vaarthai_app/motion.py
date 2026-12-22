"""Motion for the glass UI: eased, interruptible values on one shared clock.

    self._hover = Eased(self, self.update)      # owner widget, what to repaint
    self._hover.to(1.0, HOVER_IN)               # from wherever it is right now
    ... paint with self._hover.value ...

One curve everywhere: a critically damped spring. It starts gently, lands
gently and never overshoots, so nothing bounces. A new target always continues
from the current value; reversing direction drops the old speed, so feedback
answers the pointer at once instead of coasting on. Durations are settle times
(99 % of the way); 90 % is reached after about 0.6 of that.

The clock is a single timer that runs only while a value is moving or a loop is
registered. At rest there is no timer at all, hence no idle CPU.

Windows "Animation effects" off: `to()` lands immediately. Every state change
stays visible, it just isn't animated.
"""

import ctypes
import ctypes.wintypes as wt
import math
from time import perf_counter

from PySide6.QtCore import QEvent, QObject, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractButton, QWidget
from shiboken6 import isValid

FRAME_MS = 16            # 60 fps
_MAX_STEP = 0.034        # s; a stall slows the motion down instead of skipping ahead

# ---------- settle times in seconds ----------
HOVER_IN, HOVER_OUT = 0.16, 0.26     # arrive fast, leave unhurried
PRESS_IN, PRESS_OUT = 0.08, 0.22
FADE_IN, FADE_OUT = 0.26, 0.14       # text and icons: the old one clears first
BLEND = 0.28                         # colour changes between states
SLIDE = 0.24                         # switch knob, keycap width
PANEL_OPEN, PANEL_CLOSE = 0.32, 0.24

_K = 6.64                            # (1 + k) * exp(-k) = 0.01
_SPI_GETCLIENTAREAANIMATION = 0x1042


def animations_enabled() -> bool:
    """Windows 'Animation effects' (Settings > Accessibility > Visual effects)."""
    on = wt.BOOL(True)
    ok = ctypes.windll.user32.SystemParametersInfoW(_SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(on), 0)
    return bool(on.value) if ok else True


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def ramp(t: float, start: float, end: float) -> float:
    """0 before `start`, 1 after `end`, smooth in between: staggers one value."""
    t = min(1.0, max(0.0, (t - start) / (end - start)))
    return t * t * (3 - 2 * t)


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """Blend two colours, weighting by alpha so fading to clear never greys."""
    if t <= 0:
        return QColor(a)
    if t >= 1:
        return QColor(b)
    aa, ba = a.alphaF(), b.alphaF()
    alpha = lerp(aa, ba, t)
    if alpha <= 0:
        return QColor(0, 0, 0, 0)
    k = ba * t / alpha
    return QColor.fromRgbF(lerp(a.redF(), b.redF(), k), lerp(a.greenF(), b.greenF(), k),
                           lerp(a.blueF(), b.blueF(), k), alpha)


class _Clock(QObject):
    """The only timer. Stops itself as soon as nothing is moving."""

    def __init__(self):
        super().__init__()
        self._timer = QTimer(self, interval=FRAME_MS, timeout=self._tick)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._last = None            # time of the previous frame, None before the first
        self._moving: dict["Eased", None] = {}
        self._loops: dict[QWidget, object] = {}

    @property
    def running(self) -> bool:
        return self._timer.isActive()

    def _wake(self) -> None:
        if isValid(self._timer) and not self._timer.isActive():     # gone while the app shuts down
            self._last = None
            self._timer.start()

    def add(self, value: "Eased") -> None:
        self._moving[value] = None
        self._wake()

    def discard(self, value: "Eased") -> None:
        self._moving.pop(value, None)

    def loop(self, owner: QWidget, step) -> None:
        """Call step(dt) every frame until unloop(); for waveform and spinner."""
        self._loops[owner] = step
        self._wake()

    def unloop(self, owner: QWidget) -> None:
        self._loops.pop(owner, None)

    def _tick(self) -> None:
        now = perf_counter()
        # the first frame counts as one nominal step, however long the work
        # that set things moving took
        dt = FRAME_MS / 1000 if self._last is None else min(now - self._last, _MAX_STEP)
        self._last = now
        for value in list(self._moving):
            if value in self._moving:       # an earlier callback may have stopped it
                value._step(dt)
        for owner, step in list(self._loops.items()):
            if not isValid(owner):
                self._loops.pop(owner, None)
            elif owner.isVisible():
                step(dt)
        if not self._moving and not any(isValid(o) and o.isVisible() for o in self._loops):
            self._timer.stop()


clock = _Clock()


class Eased:
    """A number that eases to its target. `value` is always safe to paint."""

    __slots__ = ("_owner", "_changed", "value", "target", "_speed", "_rate", "_then", "_eps",
                 "__weakref__")

    def __init__(self, owner: QWidget, changed, value: float = 0.0, eps: float = 0.003):
        self._owner = owner          # invisible owner: nothing to animate, land at once
        self._changed = changed      # called after every change, usually an update()
        self.value = self.target = float(value)
        self._speed = 0.0
        self._rate = 1.0
        self._then = None
        self._eps = eps              # what counts as arrived; about 0.3 for pixels

    @property
    def moving(self) -> bool:
        return self in clock._moving

    def to(self, target: float, settle: float, then=None) -> None:
        """Ease to target; `then` runs on arrival, not if interrupted."""
        target = float(target)
        self._then = then
        if target == self.target and self.moving:
            return
        self.target = target
        if self.value == target or not self._owner.isVisible() or not animations_enabled():
            self._land()
            return
        if self._speed * (target - self.value) < 0:
            self._speed = 0.0
        self._rate = _K / settle
        clock.add(self)

    def jump(self, value: float) -> None:
        self._then = None
        self.target = float(value)
        self._land()

    def _land(self) -> None:
        clock.discard(self)
        changed = self.value != self.target
        self.value, self._speed = self.target, 0.0
        if changed:
            self._changed()
        then, self._then = self._then, None
        if then:
            then()

    def _step(self, dt: float) -> None:
        if not isValid(self._owner):
            clock.discard(self)
            return
        if not self._owner.isVisible():
            self._land()
            return
        # exact solution of the critically damped spring, so frame rate and
        # dropped frames don't change the path
        w, gap = self._rate, self.value - self.target
        b = self._speed + w * gap
        decay = math.exp(-w * dt)
        new_gap = (gap + b * dt) * decay
        self._speed = (b - w * (gap + b * dt)) * decay
        if abs(new_gap) < self._eps or new_gap * gap < 0:
            self._land()
        else:
            self.value = self.target + new_gap
            self._changed()


class EasedColor:
    """A colour that blends to its target, interruptible like Eased."""

    __slots__ = ("_t", "_from", "target")

    def __init__(self, owner: QWidget, changed, color: QColor):
        self._t = Eased(owner, changed, 1.0)
        self._from = self.target = QColor(color)

    @property
    def value(self) -> QColor:
        return mix(self._from, self.target, self._t.value)

    def to(self, color: QColor, settle: float = BLEND) -> None:
        if color == self.target:
            return
        self._from, self.target = self.value, QColor(color)
        self._t.value = 0.0          # same colour on screen: _from is what was showing
        self._t._speed = 0.0
        self._t.target = 0.0
        self._t.to(1.0, settle)

    def jump(self, color: QColor) -> None:
        self._from = self.target = QColor(color)
        self._t.jump(1.0)


class Feedback(QObject):
    """Hover, press and keyboard-focus values for any widget, no subclassing.

    Repaints the widget through `changed` (default: widget.update). The focus
    value follows the keyboard only, so clicking never draws a focus ring.
    """

    _KEYBOARD = (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)

    def __init__(self, widget: QWidget, changed=None):
        super().__init__(widget)
        changed = changed or widget.update
        self.hover = Eased(widget, changed)
        self.press = Eased(widget, changed)
        self.focus = Eased(widget, changed)
        self._is_button = isinstance(widget, QAbstractButton)
        if self._is_button:          # these also fire when a press slides off and back on
            widget.pressed.connect(self.down)
            widget.released.connect(self.up)
        widget.installEventFilter(self)

    def down(self) -> None:
        self.press.to(1.0, PRESS_IN)

    def up(self) -> None:
        self.press.to(0.0, PRESS_OUT)

    def eventFilter(self, _, e) -> bool:
        t = e.type()
        if t == QEvent.Enter:
            self.hover.to(1.0, HOVER_IN)
        elif t == QEvent.Leave:
            self.hover.to(0.0, HOVER_OUT)
        elif t == QEvent.MouseButtonPress and not self._is_button:
            if e.button() == Qt.LeftButton:
                self.down()
        elif t == QEvent.MouseButtonRelease and not self._is_button:
            self.up()
        elif t == QEvent.FocusIn:
            self.focus.to(1.0 if e.reason() in self._KEYBOARD else 0.0, HOVER_IN)
        elif t == QEvent.FocusOut:
            self.focus.to(0.0, HOVER_OUT)
        elif t == QEvent.Hide:       # no Leave is guaranteed once the widget is gone
            self.hover.jump(0.0)
            self.press.jump(0.0)
        return False


class TextFade:
    """Text that cross-fades to its successor. Paint it inside any widget."""

    class _Layer:
        __slots__ = ("text", "alpha", "color", "fitted", "width")

    def __init__(self, owner: QWidget, changed, text: str, color: QColor):
        self._owner, self._changed = owner, changed
        self._color = QColor(color)
        self._layers: list[TextFade._Layer] = [self._layer(text, 1.0)] if text else []

    def _layer(self, text: str, alpha: float) -> "TextFade._Layer":
        layer = self._Layer()
        layer.text, layer.fitted, layer.width = text, text, -1
        layer.alpha = Eased(self._owner, self._changed, alpha)
        layer.color = EasedColor(self._owner, self._changed, self._color)
        return layer

    def show(self, text: str) -> None:
        """Fade to `text`; an empty string fades everything out."""
        # whatever never became visible, or is already gone, has nothing to fade from
        self._layers = [x for x in self._layers if x.alpha.value]
        incoming = next((x for x in self._layers if x.text == text), None)
        for layer in self._layers:
            if layer is not incoming:
                layer.alpha.to(0.0, FADE_OUT)
        if text:
            if incoming is None:
                incoming = self._layer(text, 0.0)
            else:
                self._layers.remove(incoming)
                incoming.color.to(self._color)
            self._layers.append(incoming)      # last = current
            incoming.alpha.to(1.0, FADE_IN)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        if self._layers and self._layers[-1].alpha.target:
            current = self._layers[-1]
            if current.alpha.value > 0.05:
                current.color.to(color)
            else:                               # not seen yet: nothing to blend from
                current.color.jump(color)

    def paint(self, p: QPainter, rect: QRect, align, bright: QColor | None = None, lift: float = 0.0) -> None:
        """Draw in `rect`, elided to its width; `lift` blends towards `bright`."""
        for layer in self._layers:
            # the lower fifth stays invisible, so two texts are never both readable
            alpha = ramp(layer.alpha.value, 0.2, 1.0)
            if not alpha:
                continue
            # text on its way out keeps the shape it was read in
            if layer.width != rect.width() and (layer.alpha.target or layer.width < 0):
                layer.width = rect.width()
                layer.fitted = p.fontMetrics().elidedText(layer.text, Qt.ElideRight, layer.width)
            color = mix(layer.color.value, bright, lift) if lift else layer.color.value
            color.setAlphaF(color.alphaF() * alpha)
            p.setPen(color)
            p.drawText(rect, align | Qt.TextSingleLine, layer.fitted)

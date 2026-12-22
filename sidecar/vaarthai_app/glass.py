"""Liquid Glass material: self-rendered frosted surfaces for floating UI.

Why not the system acrylic: SetWindowCompositionAttribute blurs a window's
whole bounding RECTANGLE, so around a rounded pill it shows as a frosted
square slab — and neither setMask nor SetWindowRgn clips it on Qt's layered
windows (tested). Instead each glass window is excluded from screen capture
(WDA_EXCLUDEFROMCAPTURE), which lets it BitBlt the desktop *behind itself*,
blur + saturate that snapshot, and paint it inside an anti-aliased shape.
Side effect: VaarthAI's windows don't appear in screenshots / screen shares.

Rules (liquid-glass skill): glass only on floating UI — pill = regular,
panel/dialog = thick; controls inside a surface are plain fills, never a
second glass layer. Fill alphas are contrast floors, see TIER_FILL.
"""

import ctypes
import ctypes.wintypes as wt
import math
import winreg
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QFrame, QWidget

from .motion import BLEND, HOVER_IN, HOVER_OUT, PRESS_IN, PRESS_OUT, Eased

# ---------- material tokens (one knob per property) ----------
FONT_FAMILY = "Segoe UI Variable Text"
INK = (14, 14, 18)  # brand neutral: glass tint and shadow colour, never pure black

# Fill alpha of INK over the blurred backdrop. Floors from worst-case maths
# (white backdrop, before blur): regular 0.66 keeps 0.80-alpha muted text at
# 4.7:1; thick 0.80 keeps 0.55-alpha captions at 4.5:1.
TIER_FILL = {"regular": 0.66, "thick": 0.80}
SOLID_FILL = 0.96        # reduce-transparency / capture-exclusion unavailable

BLUR_DOWNSCALE = 12      # backdrop is averaged at 1/12 scale ~ 24px frost
SATURATION = 1.35        # skill range 1.1-1.5; above 1.8 reads as candy
REFRESH_MS = 100         # backdrop resample rate while something behind is changing
REST_MS = 250            # ... and after REST_AFTER unchanged samples
REST_AFTER = 10
SLOW_MS = 1000           # paused: the pill is only parked there
_NOTICEABLE = 3          # smallest 8-bit change worth a repaint: fainter ones vanish under the tint

SHADOW_BLUR = 22         # px; soft, atmospheric
SHADOW_OFFSET_Y = 8
SHADOW_ALPHA = 0.42

RADIUS_SURFACE = 22      # panel / dialog; controls inside use RADIUS_SURFACE - padding

# light that follows the pointer over an interactive surface
LIGHT_RADIUS = 90        # px
LIGHT_RIM = 0.46         # added rim alpha right under the pointer
LIGHT_SHEEN = 0.06       # added sheen alpha at the top edge; text gets under half of it
LIGHT_PRESS = 0.35       # extra strength while the surface is held (dragging)
LIGHT_LAG = 0.12         # s; the light trails the pointer slightly instead of jumping

WDA_EXCLUDEFROMCAPTURE = 0x11
_PAD = 32                # extra backdrop grabbed around a window so edges frost real content


def transparency_enabled() -> bool:
    """Windows 'Transparency effects' setting (Personalization > Colors)."""
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            return winreg.QueryValueEx(key, "EnableTransparency")[0] != 0
    except OSError:
        return True


def exclude_from_capture(hwnd: int, on: bool = True) -> bool:
    return bool(ctypes.windll.user32.SetWindowDisplayAffinity(wt.HWND(int(hwnd)), WDA_EXCLUDEFROMCAPTURE if on else 0))


def _shrink(img: QImage) -> np.ndarray:
    """The snapshot averaged down to 1/BLUR_DOWNSCALE, as float BGR."""
    img = img.convertToFormat(QImage.Format_RGB32)
    sw, sh = max(2, img.width() // BLUR_DOWNSCALE), max(2, img.height() // BLUR_DOWNSCALE)
    small = img.scaled(sw, sh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    rows = np.frombuffer(small.constBits(), np.uint8).reshape(sh, small.bytesPerLine())
    return rows[:, : sw * 4].reshape(sh, sw, 4)[..., :3].astype(np.float32)


def _frost(bgr: np.ndarray, w: int, h: int, dpr: float) -> QImage:
    """Finish the blur (3x3 box + smooth upscale to w x h) and saturate."""
    sh, sw = bgr.shape[:2]
    padded = np.pad(bgr, ((1, 1), (1, 1), (0, 0)), mode="edge")
    bgr = sum(padded[dy : dy + sh, dx : dx + sw] for dy in range(3) for dx in range(3)) / 9

    luma = (bgr @ np.array([0.114, 0.587, 0.299], np.float32))[..., None]  # BGR order
    bgr = np.clip(luma + (bgr - luma) * SATURATION, 0, 255)

    out = np.full((sh, sw, 4), 255, np.uint8)
    out[..., :3] = bgr.astype(np.uint8)
    frosted = QImage(out.tobytes(), sw, sh, sw * 4, QImage.Format_RGB32).copy()
    big = frosted.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    big.setDevicePixelRatio(dpr)
    return big


class BackdropSampler(QObject):
    """Frosted snapshot of the screen behind a top-level window."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self._host = host
        self.active = False
        self.image: QImage | None = None
        self.origin = QPoint()  # global (logical) position of image's top-left
        self.hold = False       # a moving surface skips resampling: a grab would drop frames
        self._last: np.ndarray | None = None
        self._still = 0         # unchanged samples in a row
        self._slow = False
        self._timer = QTimer(self, interval=REFRESH_MS, timeout=self.refresh)

    def start(self) -> None:
        self.refresh()
        self._timer.start(SLOW_MS if self._slow else REFRESH_MS)

    def stop(self) -> None:
        self._timer.stop()

    def set_slow(self, on: bool) -> None:
        self._slow, self._still = on, 0
        self._timer.setInterval(SLOW_MS if on else REFRESH_MS)

    def refresh(self) -> None:
        host = self._host
        if self.hold or not (self.active and host.isVisible()):
            return
        screen = host.screen()
        g = host.frameGeometry().adjusted(-_PAD, -_PAD, _PAD, _PAD)
        sg = screen.geometry()
        pm = screen.grabWindow(0, g.x() - sg.x(), g.y() - sg.y(), g.width(), g.height())
        if pm.isNull():
            return
        small = _shrink(pm.toImage())
        # nothing noticeable changed behind the window: skip the blur and the repaint
        last = self._last
        if (last is not None and last.shape == small.shape and g.topLeft() == self.origin
                and np.abs(last - small).max() < _NOTICEABLE):
            self._still += 1
            if self._still == REST_AFTER and not self._slow:
                self._timer.setInterval(REST_MS)
            return
        if self._still >= REST_AFTER and not self._slow:
            self._timer.setInterval(REFRESH_MS)
        self._still = 0
        self._last = small
        self.image = _frost(small, pm.width(), pm.height(), pm.devicePixelRatio())
        self.origin = g.topLeft()
        host.update()


@lru_cache(maxsize=16)
def _shadow(w: int, h: int, radius: float, dpr: float) -> QImage:
    """Soft drop shadow for a w x h rounded rect, padded by SHADOW_BLUR."""
    s = SHADOW_BLUR
    W, H = int((w + 2 * s) * dpr), int((h + 2 * s) * dpr)
    img = QImage(W, H, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(dpr, dpr)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(*INK, int(255 * SHADOW_ALPHA)))
    p.drawRoundedRect(QRectF(s, s, w, h), radius, radius)
    p.end()
    f = max(2, int(s * dpr / 4))
    small = img.scaled(max(1, W // f), max(1, H // f), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out = small.scaled(W, H, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    out.setDevicePixelRatio(dpr)
    return out


def paint_shadow(p: QPainter, rect: QRectF, radius: float, dpr: float, full_w: int, full_h: int) -> None:
    """Shadow of a surface on its way to full_w x full_h. The middle of a shadow
    is uniform, so the full one is cut to size instead of blurred every frame."""
    image = _shadow(full_w, full_h, radius, dpr)
    s = SHADOW_BLUR
    left, top = round((rect.left() - s) * dpr), round((rect.top() - s + SHADOW_OFFSET_Y) * dpr)
    w = min(image.width(), round((rect.width() + 2 * s) * dpr))
    h = min(image.height(), round((rect.height() + 2 * s) * dpr))
    for x, sx, cw in ((0, 0, w // 2), (w // 2, image.width() - (w - w // 2), w - w // 2)):
        for y, sy, ch in ((0, 0, h // 2), (h // 2, image.height() - (h - h // 2), h - h // 2)):
            p.drawImage(QRectF((left + x) / dpr, (top + y) / dpr, cw / dpr, ch / dpr), image,
                        QRectF(sx, sy, cw, ch))


def _rounded(r: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    radius = min(radius, r.height() / 2)
    path.addRoundedRect(r, radius, radius)
    return path


def paint_glass(p: QPainter, rect: QRectF, radius: float, tier: str, sampler, at: QPoint) -> None:
    """One glass surface in `rect`. `at` is the global position of p's origin."""
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    path = _rounded(r, radius)
    frosted = sampler is not None and sampler.active and sampler.image is not None
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    if frosted:
        p.drawImage(QPointF(sampler.origin - at), sampler.image)
    p.fillPath(path, QColor(*INK, int(255 * (TIER_FILL[tier] if frosted else SOLID_FILL))))
    # key light from above: a sheen that fades out by mid-height
    sheen = QLinearGradient(r.topLeft(), r.bottomLeft())
    sheen.setColorAt(0.0, QColor(255, 255, 255, 26))
    sheen.setColorAt(0.5, QColor(255, 255, 255, 5))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    p.fillPath(path, sheen)
    p.restore()

    # rim: bright where the bevel faces the light, a faint Fresnel lift at the bottom
    rim = QLinearGradient(r.topLeft(), r.bottomLeft())
    rim.setColorAt(0.0, QColor(255, 255, 255, 92))
    rim.setColorAt(0.3, QColor(255, 255, 255, 30))
    rim.setColorAt(0.75, QColor(255, 255, 255, 14))
    rim.setColorAt(1.0, QColor(255, 255, 255, 38))
    p.setPen(QPen(QBrush(rim), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


class GlassFrame(QFrame):
    """One Liquid Glass surface. Must live inside a GlassHost window.

    The material is composed once per backdrop change into `_surface`, so
    animating anything on top of it only copies the few pixels it touches.
    `interactive` surfaces also catch the light under the pointer.
    """

    hovered = Signal(bool)

    def __init__(self, radius: float, tier: str = "regular", parent=None, interactive: bool = False):
        super().__init__(parent)
        self.radius = radius
        self.tier = tier
        self.bare = False       # paint the controls only (GlassWindow images them)
        self._surface: QImage | None = None
        self._surface_at = QPointF()
        self._surface_key = None
        self._glow = QColor(0, 0, 0, 0)
        self._glow_on = Eased(self, self._update_edge)
        self.interactive = interactive
        self.light = Eased(self, self._update_light)      # 0 pointer away .. 1 over the surface
        self.held = Eased(self, self._update_light)       # 1 while pressed / dragged
        self._light_x = Eased(self, self._update_light, eps=0.3)
        self._light_y = Eased(self, self._update_light, eps=0.3)
        self._lit = QRect()
        self.setMouseTracking(interactive)

    # ----- accent ring (recording) -----

    @property
    def glow(self) -> QColor:
        """Accent ring; assign a colour to fade it in, a clear one to fade it out."""
        return QColor(self._glow) if self._glow_on.target else QColor(0, 0, 0, 0)

    @glow.setter
    def glow(self, color: QColor) -> None:
        if color.alpha():
            self._glow = QColor(color)
        self._glow_on.to(1.0 if color.alpha() else 0.0, BLEND)

    def _update_edge(self) -> None:
        # corners need the full radius, straight runs only the stroke itself
        r = self.rect()
        c = int(min(self.radius, r.height() / 2)) + 1
        self.update(QRegion(r) - QRegion(r.adjusted(c, 2, -c, -2)))

    # ----- light under the pointer -----

    def enterEvent(self, e):
        super().enterEvent(e)
        if self.interactive:
            pos = e.position()
            if self.light.value < 0.02:      # appears where the pointer came in
                self._light_x.jump(pos.x())
                self._light_y.jump(pos.y())
            self.light.to(1.0, HOVER_IN)
            self.hovered.emit(True)

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.light.to(0.0, HOVER_OUT)
        self.hovered.emit(False)

    def mouseMoveEvent(self, e):
        if self.interactive:
            self._light_x.to(e.position().x(), LIGHT_LAG)
            self._light_y.to(e.position().y(), LIGHT_LAG)
        super().mouseMoveEvent(e)            # still ignored, so the host can drag

    def hideEvent(self, e):
        super().hideEvent(e)
        self.light.jump(0.0)
        self.held.jump(0.0)
        self.hovered.emit(False)

    def set_held(self, on: bool) -> None:
        self.held.to(1.0 if on else 0.0, PRESS_IN if on else PRESS_OUT)

    def _update_light(self) -> None:
        if not self.light.value and self._lit.isNull():
            return
        now = QRect(int(self._light_x.value) - LIGHT_RADIUS - 1, 0, 2 * LIGHT_RADIUS + 3, self.height())
        self.update(self._lit.united(now) & self.rect())
        self._lit = now if self.light.value else QRect()

    def _paint_light(self, p: QPainter) -> None:
        k = self.light.value * (1 + LIGHT_PRESS * self.held.value)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = _rounded(r, self.radius)
        x, y = self._light_x.value, self._light_y.value

        def glow_at(center: QPointF, alpha: float) -> QBrush:
            g = QRadialGradient(center, LIGHT_RADIUS)
            # squared falloff: no visible edge where the light ends
            for stop, part in ((0.0, 1.0), (0.25, 0.56), (0.5, 0.25), (0.75, 0.06), (1.0, 0.0)):
                g.setColorAt(stop, QColor(255, 255, 255, round(255 * alpha * part)))
            return QBrush(g)

        p.fillPath(path, glow_at(QPointF(x, 0), LIGHT_SHEEN * k))
        p.setPen(QPen(glow_at(QPointF(x, y), LIGHT_RIM * k), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)

    # ----- painting -----

    def _compose(self) -> None:
        """Bring `_surface` up to date; does nothing while the backdrop is still."""
        sampler = getattr(self.window(), "sampler", None)
        at = self.mapToGlobal(QPoint(0, 0))
        dpr = self.devicePixelRatioF()
        behind = None
        if sampler is not None and sampler.active and sampler.image is not None:
            offset = sampler.origin - at
            behind = (sampler.image.cacheKey(), offset.x(), offset.y())
        # at 125 % or 150 % scaling the frame can start between two pixels; the
        # image keeps to the pixel grid, or the rim would be resampled
        spot = self.mapTo(self.window(), QPoint(0, 0))
        fx, fy = spot.x() * dpr % 1, spot.y() * dpr % 1
        key = (self.width(), self.height(), dpr, fx, fy, self.radius, self.tier, behind)
        if key == self._surface_key:
            return
        img = QImage(math.ceil(self.width() * dpr + fx), math.ceil(self.height() * dpr + fy),
                     QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        self._surface_at = QPointF(-fx / dpr, -fy / dpr)
        p.translate(-self._surface_at)
        paint_glass(p, QRectF(self.rect()), self.radius, self.tier, sampler, at)
        p.end()
        self._surface, self._surface_key = img, key

    def paintEvent(self, e):
        if self.bare:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self._compose()
        p.drawImage(self._surface_at, self._surface)
        if self.light.value and e.rect().intersects(self._lit):
            self._paint_light(p)
        if self._glow_on.value:
            ring = QColor(self._glow)
            ring.setAlphaF(ring.alphaF() * self._glow_on.value)
            p.setPen(QPen(ring, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(_rounded(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.radius))


class GlassHost(QWidget):
    """Frameless translucent top-level that hosts GlassFrames: owns the
    backdrop sampler and paints each visible frame's shadow beneath it."""

    def __init__(self, flags):
        super().__init__()
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.sampler = BackdropSampler(self)
        self.show_in_recordings = False

    def showEvent(self, e):
        super().showEvent(e)
        self.apply_glass()

    def set_show_in_recordings(self, on: bool) -> None:
        self.show_in_recordings = on
        if self.isVisible():
            self.apply_glass()

    def apply_glass(self) -> None:
        # without capture exclusion the sampler would grab (and blur) itself
        frosted = transparency_enabled() and not self.show_in_recordings
        self.sampler.active = exclude_from_capture(self.winId(), frosted) and frosted
        if self.sampler.active:
            self.sampler.start()
        else:
            self.sampler.stop()
            self.sampler.image = None
        self.update()

    def hideEvent(self, e):
        super().hideEvent(e)
        self.sampler.stop()

    def moveEvent(self, e):
        super().moveEvent(e)
        self.sampler.refresh()

    def paintEvent(self, _):
        p = QPainter(self)
        dpr = self.devicePixelRatioF()
        for frame in self.findChildren(GlassFrame):
            if not frame.isVisible():
                continue
            pos = frame.mapTo(self, QPoint(0, 0))
            radius = min(frame.radius, frame.height() / 2)
            shadow = _shadow(frame.width(), frame.height(), radius, dpr)
            p.drawImage(QPointF(pos.x() - SHADOW_BLUR, pos.y() - SHADOW_BLUR + SHADOW_OFFSET_Y), shadow)

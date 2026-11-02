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
import winreg
from functools import lru_cache

import numpy as np
from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QWidget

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
REFRESH_MS = 100         # backdrop resample rate while visible

SHADOW_BLUR = 22         # px; soft, atmospheric
SHADOW_OFFSET_Y = 8
SHADOW_ALPHA = 0.42

RADIUS_SURFACE = 22      # panel / dialog; controls inside use RADIUS_SURFACE - padding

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


def exclude_from_capture(hwnd: int) -> bool:
    return bool(ctypes.windll.user32.SetWindowDisplayAffinity(wt.HWND(int(hwnd)), WDA_EXCLUDEFROMCAPTURE))


def _frost(img: QImage, dpr: float) -> QImage:
    """Blur (downscale-average + 3x3 box + smooth upscale) and saturate."""
    img = img.convertToFormat(QImage.Format_RGB32)
    w, h = img.width(), img.height()
    sw, sh = max(2, w // BLUR_DOWNSCALE), max(2, h // BLUR_DOWNSCALE)
    small = img.scaled(sw, sh, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    rows = np.frombuffer(small.constBits(), np.uint8).reshape(sh, small.bytesPerLine())
    bgr = rows[:, : sw * 4].reshape(sh, sw, 4)[..., :3].astype(np.float32)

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
        self._last_key: bytes | None = None
        self._timer = QTimer(self, interval=REFRESH_MS, timeout=self.refresh)

    def start(self) -> None:
        self.refresh()
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def refresh(self) -> None:
        host = self._host
        if not (self.active and host.isVisible()):
            return
        screen = host.screen()
        g = host.frameGeometry().adjusted(-_PAD, -_PAD, _PAD, _PAD)
        sg = screen.geometry()
        pm = screen.grabWindow(0, g.x() - sg.x(), g.y() - sg.y(), g.width(), g.height())
        if pm.isNull():
            return
        image = _frost(pm.toImage(), pm.devicePixelRatio())
        # skip the repaint when nothing behind the window changed
        key = bytes(image.scaled(16, 8).constBits())
        if key == self._last_key and g.topLeft() == self.origin:
            return
        self._last_key = key
        self.image, self.origin = image, g.topLeft()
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


class GlassFrame(QFrame):
    """One Liquid Glass surface. Must live inside a GlassHost window."""

    def __init__(self, radius: float, tier: str = "regular", parent=None):
        super().__init__(parent)
        self.radius = radius
        self.tier = tier
        self.glow = QColor(0, 0, 0, 0)  # optional accent ring (recording)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = min(self.radius, r.height() / 2)
        path = QPainterPath()
        path.addRoundedRect(r, radius, radius)

        sampler = getattr(self.window(), "sampler", None)
        frosted = sampler is not None and sampler.active and sampler.image is not None
        p.save()
        p.setClipPath(path)
        if frosted:
            p.drawImage(QPointF(sampler.origin - self.mapToGlobal(QPoint(0, 0))), sampler.image)
        p.fillPath(path, QColor(*INK, int(255 * (TIER_FILL[self.tier] if frosted else SOLID_FILL))))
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
        if self.glow.alpha():
            p.setPen(QPen(self.glow, 1.5))
            p.drawPath(path)


class GlassHost(QWidget):
    """Frameless translucent top-level that hosts GlassFrames: owns the
    backdrop sampler and paints each visible frame's shadow beneath it."""

    def __init__(self, flags):
        super().__init__()
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.sampler = BackdropSampler(self)

    def showEvent(self, e):
        super().showEvent(e)
        # without capture exclusion the sampler would grab (and blur) itself
        self.sampler.active = transparency_enabled() and exclude_from_capture(self.winId())
        if self.sampler.active:
            self.sampler.start()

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

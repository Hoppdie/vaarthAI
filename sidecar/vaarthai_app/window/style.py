"""Look of the full window: colours, type, stylesheet, motion preference.

Same ink, white, green, amber and red as the pill (glass.py, controls.py), but
opaque. Glass belongs to floating controls; this window is for reading, so
every surface here is a solid colour with a known contrast ratio.
"""

import ctypes
import winreg

from PySide6.QtGui import QColor, QFont, QGuiApplication

from ..controls import OK, REC, WARN
from ..glass import INK

# ---------- surfaces ----------
SIDE = QColor(*INK)                 # sidebar: the pill's own ink
BG = QColor(20, 20, 25)             # page
CARD = QColor(30, 30, 37)
HOVER = QColor(39, 39, 48)
FIELD = QColor(15, 15, 19)          # inset: text goes in here
LINE = QColor(47, 47, 57)           # decorative separators only

# ---------- foregrounds: ratios are against CARD, the lightest resting surface ----------
TEXT = QColor(243, 243, 247)        # 14.9:1
TEXT_2 = QColor(192, 192, 204)      # 9.1:1
TEXT_3 = QColor(158, 158, 172)      # 6.2:1, captions
EDGE = QColor(124, 124, 139)        # 3.9:1, outlines that mark a control
GOOD = QColor(OK)
CAUTION = QColor(WARN)
DANGER = QColor(255, 128, 120)      # REC lightened until it holds 4.5:1 as text
LIVE = QColor(REC)

# ---------- layout ----------
RADIUS_CARD = 14
RADIUS_CONTROL = 8
COLUMN_MAX = 1160                   # content never gets wider than this
TWO_COLUMNS_FROM = 780              # content width where cards sit side by side
SIDEBAR_WIDE, SIDEBAR_NARROW = 216, 196
COMPACT_BELOW = 960                 # window width

FAMILIES = ["Segoe UI Variable Text", "Segoe UI Variable", "Segoe UI", "Nirmala UI"]
FAMILIES_DISPLAY = ["Segoe UI Variable Display", "Segoe UI Variable", "Segoe UI", "Nirmala UI"]


def _text_scale() -> float:
    """Windows Settings, Accessibility, Text size (100 to 225 %). Qt ignores it."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
            return min(1.6, max(1.0, winreg.QueryValueEx(key, "TextScaleFactor")[0] / 100))
    except OSError:
        return 1.0


TEXT_SCALE = _text_scale()

BODY, SMALL, HEAD, TITLE = 10.5, 9.5, 11.5, 20


def font(size: float = BODY, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont()
    f.setFamilies(FAMILIES_DISPLAY if size >= 16 else FAMILIES)
    f.setPointSizeF(size * TEXT_SCALE)
    f.setWeight(weight)
    return f


def css(c: QColor) -> str:
    return f"rgba({c.red()},{c.green()},{c.blue()},{c.alphaF():.3f})"


def mix(a: QColor, b: QColor, t: float) -> QColor:
    """a to b, for hover fades."""
    return QColor(*(round(x + (y - x) * t) for x, y in
                    zip((a.red(), a.green(), a.blue(), a.alpha()),
                        (b.red(), b.green(), b.blue(), b.alpha()))))


def animations_on() -> bool:
    """Windows Settings, Accessibility, Visual effects, Animation effects."""
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(on), 0)  # SPI_GETCLIENTAREAANIMATION
    return bool(on.value)


def dark_title_bar(hwnd: int) -> None:
    """Match the native title bar to the page (Windows 11; older builds ignore it)."""
    if QGuiApplication.platformName() != "windows":
        return
    dwm = ctypes.windll.dwmapi
    rgb = ctypes.c_int(BG.red() | BG.green() << 8 | BG.blue() << 16)
    for attribute, value in ((20, ctypes.c_int(1)), (35, rgb)):  # immersive dark mode, caption colour
        dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attribute, ctypes.byref(value), 4)


def stylesheet() -> str:
    """Only what is not hand-painted: text fields, lists, menus, scroll bars."""
    return f"""
    QWidget#page, QWidget#column, QDialog {{ background: {css(BG)}; }}
    QLabel {{ background: transparent; }}
    QLineEdit, QPlainTextEdit, QComboBox {{
        color: {css(TEXT)}; background: {css(FIELD)}; border: 1px solid {css(EDGE)};
        border-radius: {RADIUS_CONTROL}px; padding: 6px 10px;
        selection-background-color: {css(TEXT)}; selection-color: {css(SIDE)};
    }}
    QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover {{ border-color: {css(TEXT_3)}; }}
    QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {{
        border: 2px solid {css(TEXT)}; padding: 5px 9px;
    }}
    QLineEdit:disabled {{ color: {css(TEXT_3)}; border-color: {css(LINE)}; }}
    QComboBox {{ padding-right: 28px; }}
    QComboBox:focus {{ padding-right: 27px; }}
    QComboBox::drop-down {{ border: none; width: 28px; }}
    QComboBox::down-arrow {{ image: none; }}
    QComboBox QAbstractItemView, QMenu {{
        color: {css(TEXT)}; background: {css(CARD)}; border: 1px solid {css(EDGE)};
        selection-background-color: {css(TEXT)}; selection-color: {css(SIDE)}; outline: 0;
    }}
    QMenu {{ padding: 4px; }}
    QMenu::item {{ padding: 7px 28px 7px 14px; border-radius: 6px; }}
    QMenu::item:selected {{ color: {css(SIDE)}; background: {css(TEXT)}; }}
    QToolTip {{
        color: {css(TEXT)}; background: {css(CARD)}; border: 1px solid {css(EDGE)}; padding: 4px 6px;
    }}
    QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {css(EDGE)}; border-radius: 4px; min-height: 36px; }}
    QScrollBar::handle:vertical:hover {{ background: {css(TEXT_3)}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """

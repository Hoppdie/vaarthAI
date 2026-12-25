"""Sidebar: name, sections, and a status line that is visible from every page."""

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QTabBar, QVBoxLayout, QWidget

from . import icons
from .buttons import ToolButton
from .parts import Text, caption
from .style import (CAUTION, DANGER, GOOD, HEAD, LINE, LIVE, SIDE, SMALL, TEXT, TEXT_2, TEXT_3, animations_on, font)

SECTIONS = (("home", "Home"), ("history", "History"), ("dictionary", "Dictionary"), ("settings", "Settings"),
            ("help", "Help and feedback"))
KEYS = tuple(k for k, _ in SECTIONS)


_LEFT, _RIGHT = 42, 6  # inside a section's row: icon to the left, air to the right
_WRAP = Qt.AlignVCenter | Qt.AlignLeft | Qt.TextWordWrap


class Sections(QTabBar):
    """A vertical tab bar, so arrow keys and screen readers treat it as one."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setShape(QTabBar.RoundedWest)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setUsesScrollButtons(False)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFont(font(weight=QFont.Medium))
        self.setAccessibleName("Sections")
        self.scroller = None  # callable giving the open page's scroll area
        self._hover = -1
        self._ring = False
        self._mark = 0.0
        self._slide = QVariantAnimation(self, duration=190, easingCurve=QEasingCurve.OutCubic)
        self._slide.valueChanged.connect(self._set_mark)
        for _, label in SECTIONS:
            self.addTab(label)
        self.currentChanged.connect(self._glide)

    def tabSizeHint(self, i) -> QSize:
        # a name too long for one line wraps to two: Tamil names often are
        width = self.parentWidget().width() - 20
        text = QFontMetricsF(self.font()).boundingRect(QRectF(0, 0, width - _LEFT - _RIGHT, 200), _WRAP, self.tabText(i))
        return QSize(width, round(max(42.0, text.height() + 20)))

    minimumTabSizeHint = tabSizeHint

    def sizeHint(self) -> QSize:
        rows = [self.tabSizeHint(i) for i in range(self.count())]
        return QSize(rows[0].width(), sum(r.height() for r in rows))

    minimumSizeHint = sizeHint

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.updateGeometry()  # another width may wrap a name, and need another height

    def _set_mark(self, v) -> None:
        self._mark = float(v)
        self.update()

    def _glide(self, i: int) -> None:
        self._slide.stop()
        if not (self.isVisible() and animations_on()):
            self._set_mark(i)
            return
        self._slide.setStartValue(self._mark)
        self._slide.setEndValue(float(i))
        self._slide.start()

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self._hover = self.tabAt(e.position().toPoint())
        self.update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self._hover = -1
        self.update()

    def focusInEvent(self, e):
        # opening the window puts the focus here; the ring waits until a key is used
        self._ring = e.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason, Qt.ShortcutFocusReason)
        super().focusInEvent(e)

    def keyPressEvent(self, e):
        self._ring = True
        step = {Qt.Key_Down: 1, Qt.Key_Up: -1}.get(e.key())
        if step:
            self.setCurrentIndex(max(0, min(self.count() - 1, self.currentIndex() + step)))
        elif e.key() in (Qt.Key_Home, Qt.Key_End):
            self.setCurrentIndex(0 if e.key() == Qt.Key_Home else self.count() - 1)
        elif e.key() in (Qt.Key_PageDown, Qt.Key_PageUp) and self.scroller and self.scroller():
            bar = self.scroller().verticalScrollBar()
            bar.setValue(bar.value() + bar.pageStep() * (1 if e.key() == Qt.Key_PageDown else -1))
        else:
            super().keyPressEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(self.font())
        # the marker slides between two rows, which may differ in height
        i = min(int(self._mark), self.count() - 1)
        a, b, t = QRectF(self.tabRect(i)), QRectF(self.tabRect(min(i + 1, self.count() - 1))), self._mark - i
        chosen = QRectF(a.x(), a.y() + (b.y() - a.y()) * t, a.width(), a.height() + (b.height() - a.height()) * t)
        chosen.adjust(0, 2, 0, -2)
        p.setPen(QPen(TEXT, 2) if self._ring and self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 28))
        p.drawRoundedRect(chosen.adjusted(1, 1, -1, -1), 9, 9)
        for i, (key, _) in enumerate(SECTIONS):
            r = QRectF(self.tabRect(i))
            on = i == self.currentIndex()
            if i == self._hover and not on:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 13))
                p.drawRoundedRect(r.adjusted(1, 3, -1, -3), 9, 9)
            color = TEXT if on or i == self._hover else TEXT_2
            icons.draw(p, key, QRectF(r.x() + 12, r.center().y() - 9, 18, 18), color)
            p.setPen(color)
            p.drawText(r.adjusted(_LEFT, 0, -_RIGHT, 0), _WRAP, self.tabText(i))


class _Dot(QWidget):
    def __init__(self):
        super().__init__()
        self.color = TEXT_3
        self.setFixedSize(10, 10)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(QPointF(5, 5), 4, 4)


class _Mark(QWidget):
    """The microphone from the pill and the tray icon."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(34, 34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.setBrush(QColor(255, 255, 255, 20))
        p.drawEllipse(QRectF(1, 1, 32, 32))
        icons.draw(p, "mic", QRectF(8, 8, 18, 18), TEXT)


class Sidebar(QFrame):
    _STATES = {"loading": ("Loading…", TEXT_3), "recording": ("Recording", LIVE),
               "transcribing": ("Writing…", TEXT),
               "writing": ("Writing a prompt…", TEXT), "error": ("Needs attention", DANGER)}

    def __init__(self, parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(10, 18, 10, 10)
        v.setSpacing(0)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(Text("VaarthAI", TEXT, HEAD, QFont.DemiBold, wrap=False))
        names.addWidget(Text("வார்த்தை", TEXT_3, SMALL, wrap=False))
        brand.addWidget(_Mark())
        brand.addLayout(names, 1)
        v.addLayout(brand)
        v.addSpacing(18)
        self.sections = Sections(self)
        v.addWidget(self.sections)
        v.addStretch(1)
        foot = QHBoxLayout()
        foot.setContentsMargins(10, 0, 4, 0)
        foot.setSpacing(9)
        self._dot = _Dot()
        self._words = caption("", TEXT_2)
        foot.addWidget(self._dot)
        foot.addWidget(self._words, 1)
        self.collapse = ToolButton("collapse", "Show only the floating bar")
        foot.addWidget(self.collapse)
        v.addLayout(foot)
        self.show_status("loading", False)

    def show_status(self, state: str, paused: bool) -> None:
        words, self._dot.color = self._STATES.get(state, ("Paused", CAUTION) if paused else ("Ready", GOOD))
        self._words.setText(words)
        self._dot.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), SIDE)
        p.fillRect(QRectF(self.width() - 1, 0, 1, self.height()), LINE)

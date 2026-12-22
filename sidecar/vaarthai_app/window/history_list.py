"""The list on the History page: a real list view, so arrow keys, type size and
screen readers work as in any list, with the rows painted here.

Each row wraps to three lines; the current row opens up to its full text.
"""

from datetime import datetime

from PySide6.QtCore import (QAbstractListModel, QEvent, QLocale, QModelIndex, QPointF, QRect, QRectF, QSize, Qt, QTime,
                            QTimer, Signal)
from PySide6.QtGui import QFont, QFontMetricsF, QPainter, QPen, QTextLayout, QTextOption
from PySide6.QtWidgets import QListView, QMenu, QStyle, QStyledItemDelegate, QToolTip

from ..history import Entry
from . import icons
from .style import (BODY, CARD, CAUTION, GOOD, HOVER, LINE, RADIUS_CONTROL, SMALL, TEXT, TEXT_2, TEXT_3, font)

DOUBTFUL = 0.6  # same line the pill draws before it lights the pen
ACTIONS = (("copy", "Copy text"), ("fix", "Correct a word"), ("delete", "Delete"))
_ICONS = {"copy": "copy", "fix": "pen", "delete": "trash"}
_BUTTON = 32
_PAD_X, _PAD_Y, _GAP = 14, 11, 6
_CLAMP = 3


def clock(when: float) -> str:
    t = datetime.fromtimestamp(when)
    return QLocale.system().toString(QTime(t.hour, t.minute), QLocale.ShortFormat)


def day(when: float) -> str:
    d = datetime.fromtimestamp(when).date()
    ago = (datetime.now().date() - d).days
    if ago in (0, 1):
        return ("Today", "Yesterday")[ago]
    return QLocale.system().toString(d, QLocale.LongFormat)


def tags(e: Entry, mark_saved: bool = True) -> list[tuple[str, object]]:
    out = []
    if e.confidence is not None and 0 <= e.confidence < DOUBTFUL and not e.fixed:
        out.append(("Check this one", CAUTION))
    if e.fixed:
        out.append(("Corrected", GOOD))
    if e.saved and mark_saved:
        out.append(("Recording saved", TEXT_3))
    return out


class HistoryModel(QAbstractListModel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.entries: list[Entry] = []
        self.mark_saved = True  # pointless on the page where everything is saved

    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.entries)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        e = self.entries[index.row()]
        if role == Qt.DisplayRole:
            return e.text
        if role == Qt.AccessibleTextRole:
            return ". ".join([e.text, f"{day(e.when)} {clock(e.when)}", *(t for t, _ in tags(e, self.mark_saved))])
        if role == Qt.UserRole:
            return e
        return None

    def show_entries(self, entries: list[Entry]) -> None:
        self.beginResetModel()
        self.entries = list(entries)
        self.endResetModel()

    def starts_day(self, row: int) -> bool:
        return row == 0 or day(self.entries[row].when) != day(self.entries[row - 1].when)


def _lay_out(text: str, f: QFont, width: float, limit: int | None) -> tuple[list[QTextLayout], float]:
    """Wrap text into line-sized layouts, eliding the last one when over the limit."""
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    full = QTextLayout(text, f)
    full.setTextOption(option)
    full.beginLayout()
    spans = []
    while (line := full.createLine()).isValid():
        line.setLineWidth(width)
        spans.append((line.textStart(), line.textLength()))
    full.endLayout()
    rows = []
    for i, (start, length) in enumerate(spans[:limit]):
        piece = text[start:start + length].rstrip()
        if limit and i == limit - 1 and len(spans) > limit:
            piece = QFontMetricsF(f).elidedText(text[start:start + length + 60], Qt.ElideRight, width)
        rows.append(piece)
    out, height = [], 0.0
    for piece in rows:
        lay = QTextLayout(piece, f)
        lay.beginLayout()
        line = lay.createLine()
        line.setLineWidth(width + 40)
        lay.endLayout()
        line.setPosition(QPointF(0, height))
        height += line.height() * 1.12  # Tamil vowel signs need the extra leading
        out.append(lay)
    return out, height


class _Rows(QStyledItemDelegate):
    """Paints one entry. Geometry is worked out once, in _shape, for size, paint and clicks."""

    def __init__(self, view: "HistoryList"):
        super().__init__(view)
        self.view = view
        self.text_font = font(BODY + 0.5)
        self.small = font(SMALL)
        self.day_font = font(SMALL, QFont.DemiBold)
        self.time_w = QFontMetricsF(self.small).horizontalAdvance("00:00 mm") + 14

    def _shape(self, index, width: int):
        e: Entry = index.data(Qt.UserRole)
        head = QFontMetricsF(self.day_font).height() + 20 if index.model().starts_day(index.row()) else 0
        stacked = width < 460  # too narrow for a time column: it goes above the text
        left = _PAD_X + (0 if stacked else self.time_w)
        text_w = width - left - _PAD_X - len(ACTIONS) * _BUTTON - 10
        opened = index == self.view.currentIndex()
        lines, text_h = _lay_out(e.text, self.text_font, text_w, None if opened else _CLAMP)
        small_h = QFontMetricsF(self.small).height()
        top = head + _PAD_Y + (small_h + 2 if stacked else 0)
        tag_h = small_h + 4 if tags(e, index.model().mark_saved) else 0
        height = top + max(text_h + tag_h, 22) + _PAD_Y
        return e, head, stacked, left, top, lines, text_h, height

    def sizeHint(self, option, index) -> QSize:
        width = self.view.viewport().width()
        return QSize(width, round(self._shape(index, width)[-1]) + _GAP)

    def buttons(self, rect: QRect, index) -> dict[str, QRect]:
        head = self._shape(index, rect.width())[1]
        x = rect.right() - _PAD_X + 4 - len(ACTIONS) * _BUTTON
        return {key: QRect(x + i * _BUTTON, round(rect.top() + head + 7), _BUTTON, _BUTTON)
                for i, (key, _) in enumerate(ACTIONS)}

    def paint(self, p: QPainter, option, index) -> None:
        e, head, stacked, left, top, lines, _, height = self._shape(index, option.rect.width())
        r = option.rect
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if head:
            p.setFont(self.day_font)
            p.setPen(TEXT_2)
            p.drawText(QRectF(r.x() + 2, r.y(), r.width(), head - 7), Qt.AlignBottom | Qt.AlignLeft, day(e.when))
        body = QRectF(r.x() + 1, r.y() + head, r.width() - 2, height - head)
        current = index == self.view.currentIndex()
        hovered = bool(option.state & QStyle.State_MouseOver)
        focused = current and self.view.hasFocus() and self.view.keyboard
        p.setPen(QPen(TEXT, 2) if focused else QPen(LINE, 1))
        p.setBrush(HOVER if current or hovered else CARD)
        p.drawRoundedRect(body.adjusted(1, 1, -1, -1), 10, 10)

        small_h = QFontMetricsF(self.small).height()
        p.setFont(self.small)
        p.setPen(TEXT_3)
        time_y = r.y() + head + _PAD_Y + (0 if stacked else 2)
        p.drawText(QRectF(r.x() + _PAD_X, time_y, self.time_w + 20, small_h), Qt.AlignLeft, clock(e.when))

        p.setPen(TEXT)
        origin = QPointF(r.x() + left, r.y() + top)
        for lay in lines:
            lay.draw(p, origin)
        y = r.y() + height - _PAD_Y - small_h
        x = r.x() + left
        for label, color in tags(e, index.model().mark_saved):
            p.setPen(color)
            p.setFont(self.small)
            w = QFontMetricsF(self.small).horizontalAdvance(label)
            p.drawText(QRectF(x, y, w + 4, small_h), Qt.AlignLeft, label)
            x += w + 18

        if current or hovered:
            for key, box in self.buttons(r, index).items():
                over = self.view.pointed == (index.row(), key)
                if over:
                    p.setPen(Qt.NoPen)
                    p.setBrush(LINE.lighter(130))
                    p.drawRoundedRect(QRectF(box).adjusted(1, 1, -1, -1), RADIUS_CONTROL, RADIUS_CONTROL)
                done = key == "copy" and self.view.copied == e.id
                icons.draw(p, "check" if done else _ICONS[key], QRectF(box).adjusted(7.5, 7.5, -7.5, -7.5),
                           GOOD if done else (TEXT if over else TEXT_2))
        p.restore()


class HistoryList(QListView):
    action = Signal(str, object)  # copy | fix | delete, Entry

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pointed: tuple[int, str] | None = None
        self.copied = ""
        self.keyboard = False
        self.rows = HistoryModel(self)
        self.setModel(self.rows)
        self.setItemDelegate(_Rows(self))
        self.setFrameShape(QListView.NoFrame)
        self.setVerticalScrollMode(QListView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSelectionMode(QListView.SingleSelection)
        self.setMouseTracking(True)
        self.setStyleSheet("QListView { background: transparent; outline: 0; }")
        self.setAccessibleName("Dictations, newest first")
        self.setAccessibleDescription("Enter copies, F2 corrects, Delete deletes")
        self._settle = QTimer(self, singleShot=True, interval=1600)
        self._settle.timeout.connect(lambda: self.show_copied(""))

    def show_entries(self, entries: list[Entry]) -> None:
        """Replace the rows, staying on the same entry or the one that took its place."""
        row = self.currentIndex().row()
        now = self.currentIndex().data(Qt.UserRole)
        self.pointed = None
        self.rows.show_entries(entries)
        if entries:
            at = next((i for i, e in enumerate(entries) if now and e.id == now.id), min(max(row, 0), len(entries) - 1))
            self.setCurrentIndex(self.rows.index(at))

    def show_copied(self, entry_id: str) -> None:
        self.copied = entry_id
        self.viewport().update()
        if entry_id:
            self._settle.start()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.scheduleDelayedItemsLayout()  # rows wrap to the width; Qt's own mode waits 100 ms

    def currentChanged(self, now, before):
        super().currentChanged(now, before)
        self.scheduleDelayedItemsLayout()  # the current row shows its full text

    def _run(self, key: str) -> None:
        entry = self.currentIndex().data(Qt.UserRole)
        if entry:
            self.action.emit(key, entry)

    def keyPressEvent(self, e):
        self.keyboard = True
        keys = {Qt.Key_Return: "copy", Qt.Key_Enter: "copy", Qt.Key_F2: "fix", Qt.Key_Delete: "delete"}
        if e.key() in keys:
            self._run(keys[e.key()])
        elif e.modifiers() == Qt.ControlModifier and e.key() == Qt.Key_C:
            self._run("copy")
        elif e.key() == 0 or e.text().strip() and not e.modifiers():
            e.ignore()  # no type-to-select: dictated text would move the selection
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        self.keyboard = e.reason() != Qt.MouseFocusReason
        super().focusInEvent(e)

    def _hit(self, pos) -> tuple[int, str] | None:
        index = self.indexAt(pos)
        if index.isValid():
            for key, box in self.itemDelegate().buttons(self.visualRect(index), index).items():
                if box.contains(pos):
                    return index.row(), key
        return None

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        hit = self._hit(e.position().toPoint())
        if hit != self.pointed:
            self.pointed = hit
            self.viewport().setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            self.viewport().update()

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.pointed = None
        self.viewport().update()

    def mousePressEvent(self, e):
        self.keyboard = False
        hit = self._hit(e.position().toPoint())
        super().mousePressEvent(e)  # may open the row up, so the hit is taken first
        if hit and e.button() == Qt.LeftButton:
            self.setCurrentIndex(self.rows.index(hit[0]))
            self._run(hit[1])

    def contextMenuEvent(self, e):
        index = self.currentIndex() if e.reason() == e.Reason.Keyboard else self.indexAt(e.pos())
        if not index.isValid():
            return
        self.setCurrentIndex(index)
        menu = QMenu(self)
        for (key, label), keys in zip(ACTIONS, ("Ctrl+C", "F2", "Del")):
            menu.addAction(f"{label}\t{keys}").triggered.connect(lambda _=False, k=key: self._run(k))
        spot = self.visualRect(index).center() if e.reason() == e.Reason.Keyboard else e.pos()
        menu.exec(self.viewport().mapToGlobal(spot))
        menu.deleteLater()

    def viewportEvent(self, e):
        if e.type() == QEvent.ToolTip:
            hit = self._hit(e.pos())
            QToolTip.showText(e.globalPos(), dict(ACTIONS)[hit[1]] if hit else "", self)
            return True
        return super().viewportEvent(e)

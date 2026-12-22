"""Building blocks shared by the pages: text, cards, rows, fields, page, toast."""

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QAccessible, QAccessibleAnnouncementEvent, QColor, QFont, QIcon, QKeySequence, QPainter,
                           QPen, QPixmap)
from PySide6.QtWidgets import (QBoxLayout, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea,
                               QVBoxLayout, QWidget)

from . import icons
from .buttons import Button, Toggle
from .style import (BODY, CARD, CAUTION, COLUMN_MAX, DANGER, EDGE, GOOD, HEAD, LINE, RADIUS_CARD, SMALL, TEXT, TEXT_2,
                    TEXT_3, TITLE, TWO_COLUMNS_FROM, css, font)


def announce(source: QWidget, message: str) -> None:
    """Have a screen reader say something that only appears briefly on screen."""
    QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(source, message))


class Text(QLabel):
    """Wrapping plain-text label. Plain, so a dictation can never be read as HTML."""

    def __init__(self, text: str = "", color: QColor = TEXT, size: float = BODY, weight=QFont.Normal, wrap=True):
        super().__init__(text)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(wrap)
        self.setFont(font(size, weight))
        self.set_color(color)
        if wrap:
            self.setMinimumWidth(1)  # wrap instead of forcing the window wider

    def set_color(self, color: QColor) -> None:
        self.setStyleSheet(f"color: {css(color)};")


def caption(text: str = "", color: QColor = TEXT_3) -> Text:
    return Text(text, color, SMALL)


class Glyph(QWidget):
    """A still icon. Decorative: the words next to it carry the meaning."""

    def __init__(self, name: str, color: QColor = TEXT_2, size: int = 18, parent=None):
        super().__init__(parent)
        self.name, self.color = name, color
        self.setFixedSize(size, size)

    def show_as(self, name: str, color: QColor) -> None:
        self.name, self.color = name, color
        self.update()

    def paintEvent(self, _):
        icons.draw(QPainter(self), self.name, QRectF(self.rect()), self.color)


class Card(QFrame):
    """Opaque group with an optional heading and a slot for one action beside it."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 16, 20, 18)
        self.body.setSpacing(10)
        self.head = QHBoxLayout()
        self.head.setSpacing(8)
        self.title = Text(title, TEXT, HEAD, QFont.DemiBold)
        if title:
            self.setAccessibleName(title)
            self.head.addWidget(self.title, 1)
            self.body.addLayout(self.head)

    def add_action(self, button: Button) -> None:
        """Beside the heading, without making this card's heading taller than its neighbours'."""
        button.setFixedHeight(button.sizeHint().height())
        spill = max(0, (button.height() - self.title.fontMetrics().height()) // 2)
        holder = QVBoxLayout()
        holder.setSpacing(0)
        holder.addSpacing(-spill)
        holder.addWidget(button)
        holder.addSpacing(-spill)
        self.head.addLayout(holder)

    def add_row(self, row: "Row") -> None:
        row.rule = Rule()  # hidden together with the row
        self.body.addWidget(row.rule)
        holder = QHBoxLayout()
        holder.setSpacing(0)
        holder.addWidget(row)
        holder.addSpacing(-row.inset)  # line up what is visible, not the ring's margin
        self.body.addLayout(holder)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(LINE, 1))
        p.setBrush(CARD)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), RADIUS_CARD, RADIUS_CARD)


class Rule(QFrame):
    """Hairline between rows of a card."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(1)

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), LINE)


class Row(QWidget):
    """Setting: name and explanation on the left, control on the right.

    The control drops below the text when the row gets too narrow for both.
    """

    def __init__(self, name: str, note: str, control: QWidget | None = None, parent=None):
        super().__init__(parent)
        self._box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self.inset = Toggle.INSET if isinstance(control, Toggle) else 0
        self._box.setContentsMargins(0, 2, 0, 2)
        self._box.setSpacing(18)
        words = QVBoxLayout()
        words.setSpacing(2)
        self.name = Text(name, TEXT, BODY, QFont.Medium)
        self.note = caption(note)
        self.note.setVisible(bool(note))
        words.addWidget(self.name)
        words.addWidget(self.note)
        self._box.addLayout(words, 1)
        self.control = control
        if control:
            self._box.addWidget(control, 0, Qt.AlignVCenter)
            if not control.accessibleName() and not isinstance(control, Button):  # a button's text names it
                control.setAccessibleName(name)
            control.setAccessibleDescription(note)
            if isinstance(control, Toggle):
                self.name.setCursor(Qt.PointingHandCursor)
                self.name.installEventFilter(self)

    def eventFilter(self, _source, e):
        # clicking the words flips the switch, as with any check box label
        if e.type() == QEvent.MouseButtonRelease and self.control.isEnabled():
            self.control.click()
            return True
        return False

    def set_note(self, note: str) -> None:
        self.note.setText(note)
        self.note.setVisible(bool(note))
        if self.control:
            self.control.setAccessibleDescription(note)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.control and not isinstance(self.control, Toggle):
            tight = self.width() - self.control.sizeHint().width() < 210
            self._box.setDirection(QBoxLayout.TopToBottom if tight else QBoxLayout.LeftToRight)
            self._box.setAlignment(self.control, Qt.AlignLeft if tight else Qt.AlignVCenter)
            self._box.setSpacing(8 if tight else 18)


class Buttons(QWidget):
    """Buttons in a line, or stacked when their names (Tamil, large text) need more room."""

    def __init__(self, *buttons: Button, last_apart: bool = False):
        super().__init__()
        self._buttons = buttons
        self._box = QBoxLayout(QBoxLayout.LeftToRight, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(8)
        for b in buttons[:-1]:
            self._box.addWidget(b, 0, Qt.AlignLeft)
        if last_apart:
            self._box.addStretch(1)
        self._box.addWidget(buttons[-1], 0, Qt.AlignLeft)
        if not last_apart:
            self._box.addStretch(1)

    def _shown(self) -> list[Button]:
        return [b for b in self._buttons if not b.isHidden()]

    def minimumSizeHint(self) -> QSize:
        return QSize(max((b.sizeHint().width() for b in self._shown()), default=0), self._box.minimumSize().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        need = sum(b.sizeHint().width() + 8 for b in self._shown())
        self._box.setDirection(QBoxLayout.TopToBottom if need > e.size().width() + 8 else QBoxLayout.LeftToRight)


class Notice(QFrame):
    """One line of plain fact about the page, with an optional action. tone: quiet | good | warn | bad."""

    action = Signal()
    _TONES = {"quiet": ("lock", TEXT_2), "good": ("check", GOOD), "warn": ("alert", CAUTION), "bad": ("alert", DANGER)}

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = TEXT_2
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        row.setSpacing(12)
        self._icon = Glyph("lock")
        self._words = Text("", TEXT_2, SMALL)
        self._button = Button("", "quiet")
        self._button.clicked.connect(self.action)
        row.addWidget(self._icon)
        row.addWidget(self._words, 1)
        row.addWidget(self._button)
        self.setMinimumHeight(48)

    def show_text(self, text: str, tone: str = "quiet", button: str = "") -> None:
        name, self._color = self._TONES[tone]
        self._icon.show_as(name, self._color)
        self._words.setText(text)
        self._button.setText(button)
        self._button.setVisible(bool(button))
        self._button.updateGeometry()
        self.setAccessibleName(text)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        edge = QColor(self._color)
        edge.setAlpha(90)
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)


def glyph_icon(name: str, color: QColor = TEXT_2) -> QIcon:
    pm = QPixmap(QSize(40, 40))
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    icons.draw(p, name, QRectF(1, 1, 18, 18), color)
    p.end()
    return QIcon(pm)


class Field(QLineEdit):
    def __init__(self, name: str, placeholder: str = "", parent=None):
        super().__init__(parent)
        self.setAccessibleName(name)
        self.setPlaceholderText(placeholder)
        self.setFont(font())
        self.setMinimumHeight(36)
        pal = self.palette()
        pal.setColor(pal.ColorRole.PlaceholderText, TEXT_3)
        self.setPalette(pal)

    def event(self, e):
        # with nothing typed to undo, leave Ctrl+Z to the window (undo a removed word)
        if e.type() == QEvent.ShortcutOverride and e.matches(QKeySequence.Undo) and not self.isUndoAvailable():
            e.ignore()
            return False
        return super().event(e)


class SearchField(Field):
    def __init__(self, name: str, parent=None):
        super().__init__(name, name, parent)
        self.addAction(glyph_icon("search"), QLineEdit.LeadingPosition)
        clear = self.addAction(glyph_icon("close"), QLineEdit.TrailingPosition)
        clear.setToolTip("Clear search")
        clear.setVisible(False)
        clear.triggered.connect(self.clear)
        self.textChanged.connect(lambda t: clear.setVisible(bool(t)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.text():
            self.clear()
        else:
            super().keyPressEvent(e)


class Choice(QComboBox):
    """Drop-down list that only changes when the user means it to."""

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setAccessibleName(name)
        self.setFont(font())
        self.setMinimumHeight(36)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(24)

    def wheelEvent(self, e):
        e.ignore()  # scrolling the page must not switch microphones

    def keyPressEvent(self, e):
        # Dictated text arrives as characters without a key code. A list would
        # treat it as type-to-select, so talking could change the setting.
        if e.key() == 0:
            e.ignore()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        icons.draw(QPainter(self), "down", QRectF(self.width() - 27, self.height() / 2 - 8, 16, 16), TEXT_2)


class Columns(QWidget):
    """Two stacks of cards: side by side when there is room, otherwise one above the other."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._box = QBoxLayout(QBoxLayout.TopToBottom, self)
        self._box.setContentsMargins(0, 0, 0, 0)
        self._box.setSpacing(16)
        self.left, self.right = QVBoxLayout(), QVBoxLayout()
        for i, stack in enumerate((self.left, self.right)):
            stack.setSpacing(16)
            stack.setAlignment(Qt.AlignTop)
            self._box.addLayout(stack, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        wide = e.size().width() >= TWO_COLUMNS_FROM
        self._box.setDirection(QBoxLayout.LeftToRight if wide else QBoxLayout.TopToBottom)


class _Scroll(QScrollArea):
    def __init__(self, inner: QWidget):
        super().__init__()
        self.setObjectName("page")
        self.setWidget(inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # not a tab stop itself: arrows and Page Down bubble up from whatever has focus
        self.setFocusPolicy(Qt.NoFocus)
        self.setStyleSheet("QScrollArea { background: transparent; }")
        self.viewport().setAutoFillBackground(False)


class Page(QWidget):
    """Heading plus a centred column of content. `fill` pages manage their own scrolling."""

    def __init__(self, title: str, fill: bool = False, parent=None):
        super().__init__(parent)
        self.setObjectName("page")
        self.setAccessibleName(title)
        inner = QWidget()
        inner.setObjectName("column")
        self.column = QVBoxLayout(inner)
        self.column.setSpacing(14)
        self.head = QHBoxLayout()
        self.head.setSpacing(12)
        self.title = Text(title, TEXT, TITLE, QFont.DemiBold)
        self.head.addWidget(self.title, 1)
        self.column.addLayout(self.head)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.content_width = 0
        self.scroller = None if fill else _Scroll(inner)
        outer.addWidget(self.scroller or inner)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = e.size().width()
        edge = 28 if w > 700 else 20
        side = max(edge, (w - COLUMN_MAX) // 2)
        self.content_width = w - 2 * side
        self.column.setContentsMargins(side, 20, side, 24)

    def first_focus(self) -> QWidget | None:
        """Where keyboard focus goes when search is asked for; None if the page has no search."""
        return None


class Toast(QFrame):
    """Short confirmation at the bottom of the window, with an optional Undo."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 5, 8, 5)
        row.setSpacing(10)
        self._words = Text("", TEXT, BODY, wrap=False)
        self._undo = Button("Undo", "quiet")
        self._undo.clicked.connect(self._run)
        row.addWidget(self._words)
        row.addWidget(self._undo)
        self._action = None
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, message: str, undo=None) -> None:
        self._action = undo
        self._undo.setVisible(undo is not None)
        self.layout().setContentsMargins(18, 5, 8 if undo else 18, 5)
        room = self.parentWidget().width() - 80 - (90 if undo else 0)
        self._words.setText(self._words.fontMetrics().elidedText(message, Qt.ElideRight, room))
        self.setMinimumHeight(44)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self._timer.start(8000 if undo else 3000)
        announce(self.window(), message + (" Press Control Z to undo." if undo else ""))

    def undo(self) -> None:
        if self.isVisible() and self._action:
            self._run()

    def _run(self) -> None:
        action, self._action = self._action, None
        self.hide()
        if action:
            action()

    def place(self) -> None:
        host = self.parentWidget()
        self.move((host.width() - self.width()) // 2, host.height() - self.height() - 18)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(EDGE, 1))
        p.setBrush(QColor(44, 44, 53))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)

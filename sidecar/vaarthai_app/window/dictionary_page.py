"""Dictionary: the user's own words, and the built-in slang with a switch each."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetricsF, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from ..english import is_everyday
from ..glossary import key_of
from . import icons
from .buttons import Button, ToolButton, Toggle
from .parts import Card, Field, Glyph, Notice, Page, Rule, SearchField, Text, caption
from .style import CAUTION, DANGER, SMALL, TEXT, TEXT_2, TEXT_3, font

_CELL_MAX = 320  # past this a built-in is shortened, with the full text in its tooltip


class _WordForm(QWidget):
    """Two boxes and a button: used to add a word and to edit one in place."""

    submitted = Signal(str, str)
    cancelled = Signal()

    def __init__(self, action: str, heard: str = "", meaning: str = "", can_cancel: bool = False):
        super().__init__()
        self._original = heard
        self._user: dict[str, str] = {}
        self._builtin: dict[str, str] = {}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        row = QGridLayout()
        row.setHorizontalSpacing(10)
        row.setVerticalSpacing(5)
        self.heard = Field("When VaarthAI writes", "Such as gaana")
        self.meaning = Field("Use this instead", "Such as folk song")
        self.heard.setText(heard)
        self.meaning.setText(meaning)
        self.save = Button(action, "primary")
        self.save.setFixedHeight(36)
        row.addWidget(caption("When VaarthAI writes", TEXT_2), 0, 0)
        row.addWidget(caption("Use this instead", TEXT_2), 0, 2)
        row.addWidget(self.heard, 1, 0)
        row.addWidget(Glyph("arrow", TEXT_3, 16), 1, 1)
        row.addWidget(self.meaning, 1, 2)
        row.addWidget(self.save, 1, 3)
        if can_cancel:
            cancel = Button("Cancel")
            cancel.setFixedHeight(36)
            cancel.clicked.connect(self.cancelled)
            row.addWidget(cancel, 1, 4)
        row.setColumnStretch(0, 1)
        row.setColumnStretch(2, 1)
        v.addLayout(row)
        self.hint = caption()
        v.addWidget(self.hint)
        self.heard.textChanged.connect(self._check)
        self.meaning.textChanged.connect(self._check)
        self.heard.returnPressed.connect(self.meaning.setFocus)
        self.meaning.returnPressed.connect(self._submit)
        self.save.clicked.connect(self._submit)

    def know(self, user: dict[str, str], builtin: dict[str, str]) -> None:
        self._user, self._builtin = user, builtin
        self._check()

    def _check(self) -> None:
        heard, meaning = key_of(self.heard.text()), self.meaning.text().strip()
        good = bool(heard and meaning) and heard != meaning.lower()
        hint, color = "The swap happens everywhere, so avoid ordinary English words such as “mass” or “scene”.", TEXT_3
        if heard and heard == meaning.lower():
            hint, color = "Both words are the same. Change the second one.", DANGER
        elif self._user.get(heard) and heard != key_of(self._original):
            hint = f"“{heard}” is already in the dictionary. Saving replaces it."
        elif heard in self._builtin and heard not in self._user:
            hint = f"Included as “{self._builtin[heard]}”. Yours is used instead."
        elif heard and is_everyday(heard):
            hint, color = f"“{heard}” is ordinary English. Every “{heard}” would change.", CAUTION
        self.hint.setText(hint)
        self.hint.set_color(color)
        self.hint.setVisible(not (self._original and hint.startswith("The swap")))  # said once, at the top
        self.save.setEnabled(good)

    def _submit(self) -> None:
        if self.save.isEnabled():
            self.submitted.emit(key_of(self.heard.text()), self.meaning.text().strip())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.cancelled.emit()
        else:
            super().keyPressEvent(e)


class _WordRow(QWidget):
    def __init__(self, heard: str, meaning: str, note: str):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 3, 0, 3)
        row.setSpacing(10)
        words = QVBoxLayout()
        words.setSpacing(1)
        pair = QHBoxLayout()
        pair.setSpacing(10)
        left = Text(heard, TEXT, weight=QFont.DemiBold)
        right = Text(meaning, TEXT)
        pair.addWidget(left, 2)
        pair.addWidget(Glyph("arrow", TEXT_3, 14))
        pair.addWidget(right, 3)
        words.addLayout(pair)
        if note:
            words.addWidget(caption(note))
        row.addLayout(words, 1)
        self.edit = ToolButton("pen", f"Edit {heard}, {meaning}")
        self.remove = ToolButton("trash", f"Remove {heard}")
        self.edit.setToolTip("Edit")
        self.remove.setToolTip("Remove")
        row.addWidget(self.edit)
        row.addWidget(self.remove)


class _BuiltinSwitch(Toggle):
    """One built-in word as a labelled switch. The whole line is the target.

    The words are a single Tab stop: arrow keys move between them.
    """

    arrow = Signal(int, int)  # columns, rows

    def __init__(self, word: str, meaning: str, on: bool, yours: str):
        super().__init__(f"{word}, types {meaning}", on)
        self.word, self.meaning, self.yours = word, meaning, yours
        self.setMinimumSize(0, 0)
        self.setMaximumSize(16777215, 16777215)
        self._bold = font(weight=QFont.DemiBold)
        self.setFixedHeight(round(max(38.0, QFontMetricsF(self._bold).height() + 18)))
        if yours:
            self.setEnabled(False)
            self.setAccessibleName(f"{word}: your own word is used, {yours}")
        self.setToolTip(f"{word} → {yours or meaning}" + ("  (your word)" if yours else ""))

    def sizeHint(self) -> QSize:
        says = QFontMetricsF(font()).horizontalAdvance(self._says()) + 26
        w = self.INSET + 48 + QFontMetricsF(self._bold).horizontalAdvance(self.word) + says
        return QSize(min(_CELL_MAX, round(w) + 6), self.height())

    def _says(self) -> str:
        return f"{self.yours} (yours)" if self.yours else self.meaning

    def minimumSizeHint(self) -> QSize:
        return QSize(150, self.height())

    def keyPressEvent(self, e):
        step = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(e.key())
        if step:
            self.arrow.emit(*step)
        else:
            super().keyPressEvent(e)

    def track(self) -> QRectF:
        return QRectF(self.INSET, self.height() / 2 - 10.5, 36, 21)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        x = self.INSET + 36 + 12
        room = self.width() - x
        bold, plain = QFontMetricsF(self._bold), QFontMetricsF(font())
        word_w = min(bold.horizontalAdvance(self.word), room * 0.6)
        p.setFont(self._bold)
        p.setPen(TEXT if self.isChecked() and not self.yours else TEXT_3)
        p.drawText(QRectF(x, 0, word_w + 2, self.height()), Qt.AlignVCenter,
                   bold.elidedText(self.word, Qt.ElideRight, word_w + 1))
        icons.draw(p, "arrow", QRectF(x + word_w + 7, self.height() / 2 - 6, 12, 12), TEXT_3)
        x2 = x + word_w + 26
        p.setFont(font())
        p.setPen(TEXT_2 if self.isChecked() and not self.yours else TEXT_3)
        p.drawText(QRectF(x2, 0, max(0, self.width() - x2), self.height()), Qt.AlignVCenter,
                   plain.elidedText(self._says(), Qt.ElideRight, max(0, self.width() - x2 - 2)))


class DictionaryPage(Page):
    word_saved = Signal(str, str, str)      # word it replaces ("" when new), heard, meaning
    word_removed = Signal(str)
    builtin_switched = Signal(str, bool)
    file_requested = Signal()
    message = Signal(str, object)           # text, undo callable or None

    def __init__(self, parent=None):
        super().__init__("Dictionary", parent=parent)
        self._user: dict[str, str] = {}
        self._builtin: dict[str, str] = {}
        self._editing = ""
        self._focus = ""
        self._columns = 0
        self._cells: list[_BuiltinSwitch] = []
        self.column.addWidget(Text(
            "VaarthAI swaps these words after it writes the English. Changes apply from your next dictation.", TEXT_2))

        self.problem = Notice()
        self.problem.action.connect(self.file_requested)
        self.problem.hide()
        self.column.addWidget(self.problem)

        self.search = SearchField("Search dictionary")
        self.search.textChanged.connect(self._fill)
        self.column.addWidget(self.search)

        self.mine = Card("Your words")
        self.count = caption()
        self.mine.head.addWidget(self.count)
        self.add = _WordForm("Add word")
        self.add.submitted.connect(lambda h, m: self._save("", h, m))
        self.mine.body.addWidget(self.add)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(4)
        self.mine.body.addLayout(self.rows)
        self.column.addWidget(self.mine)

        self.shipped = Card("Included with VaarthAI")
        self.shipped.setAccessibleDescription("Arrow keys move between the words, Space switches one on or off")
        self.shipped_count = Text("", TEXT_3, SMALL, wrap=False)
        self.shipped.head.addWidget(self.shipped_count)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(20)
        self.grid.setVerticalSpacing(0)
        holder = QHBoxLayout()
        holder.setSpacing(0)
        holder.addSpacing(-Toggle.INSET)
        holder.addLayout(self.grid, 1)
        self.shipped.body.addLayout(holder)
        self.none = caption("No included word matches your search.")
        self.shipped.body.addWidget(self.none)
        self.column.addWidget(self.shipped)
        self.column.addStretch(1)
        QShortcut(QKeySequence("Ctrl+N"), self, self.add.heard.setFocus)

    # ---------- data in ----------

    def set_words(self, user: dict[str, str], builtin: dict[str, str]) -> None:
        """user is glossary.json as stored: a built-in mapped to "" is switched off."""
        own = lambda words: {w: m for w, m in words.items() if m}
        same_rows = self._cells and own(user) == own(self._user) and builtin == self._builtin
        self._user, self._builtin = dict(user), dict(builtin)
        self.problem.hide()
        self.mine.setEnabled(True)
        self.shipped.setEnabled(True)
        self.add.know(self._user, self._builtin)
        if same_rows:  # only switches moved: keep the focus, an open edit and the animation
            for cell in self._cells:
                cell.show_checked(user.get(cell.word) != "")
            self._count_shipped()
        else:
            self._fill()

    def set_problem(self, message: str) -> None:
        """glossary.json can't be read. Editing is blocked so it is never overwritten."""
        self.problem.show_text(f"The dictionary file has a formatting mistake, so VaarthAI left it unchanged. {message}",
                               "bad", "Open file")
        self.problem.show()
        self.mine.setEnabled(False)
        self.shipped.setEnabled(False)

    def first_focus(self) -> QWidget:
        return self.search

    # ---------- view ----------

    def _fill(self) -> None:
        query = self.search.text().strip().casefold()
        found = lambda *words: any(query in w.casefold() for w in words)
        _empty_layout(self.rows)
        own = {w: m for w, m in sorted(self._user.items()) if m}
        shown = {w: m for w, m in own.items() if found(w, m)}
        focus = None
        for word, meaning in shown.items():
            self.rows.addWidget(Rule())
            if word == self._editing:
                form = _WordForm("Save word", word, meaning, can_cancel=True)
                form.know(self._user, self._builtin)
                form.submitted.connect(lambda h, m, old=word: self._save(old, h, m))
                form.cancelled.connect(lambda w=word: self._edit("", w))
                self.rows.addWidget(form)
                focus = form.meaning
                continue
            note = f"Used instead of the included “{self._builtin[word]}”" if word in self._builtin else ""
            row = _WordRow(word, meaning, note)
            row.word = word
            row.edit.clicked.connect(lambda _=False, w=word: self._edit(w))
            row.remove.clicked.connect(lambda _=False, w=word, m=meaning: self._remove(w, m))
            self.rows.addWidget(row)
            if word == self._focus:
                focus = row.edit
        if not shown:
            self.rows.addWidget(Rule())
            self.rows.addWidget(caption("None of your words match." if own else
                                        "No words added. Add a name, a place or a slang word that comes out wrong."))
        self.count.setText(str(len(own)) if own else "")

        _empty_layout(self.grid)
        self._cells = []
        for word, meaning in sorted(self._builtin.items()):
            yours = self._user.get(word)
            if found(word, meaning, yours or ""):
                cell = _BuiltinSwitch(word, meaning, yours != "", yours or "")
                cell.toggled.connect(lambda on, w=word: self.builtin_switched.emit(w, on))
                cell.arrow.connect(lambda dx, dy, c=cell: self._step(c, dx, dy))
                cell.setFocusPolicy(Qt.ClickFocus)
                self._cells.append(cell)
                if word == self._focus and focus is None:
                    focus = cell
        self._tab_stop(next((c for c in self._cells if c.isEnabled()), None))
        self.none.setVisible(not self._cells)
        self._count_shipped()
        self._columns = 0
        self._flow()
        if focus:
            focus.setFocus(Qt.OtherFocusReason)
        self._focus = ""

    def _count_shipped(self) -> None:
        off = sum(self._user.get(w) == "" for w in self._builtin)
        self.shipped_count.setText(f"{len(self._builtin)} words" + (f", {off} switched off" if off else ""))

    def _tab_stop(self, cell: _BuiltinSwitch | None) -> None:
        for c in self._cells:
            c.setFocusPolicy(Qt.StrongFocus if c is cell else Qt.ClickFocus)

    def _step(self, cell: _BuiltinSwitch, dx: int, dy: int) -> None:
        per = -(-len(self._cells) // max(1, self._columns))
        i = self._cells.index(cell) + dx * per + dy
        while 0 <= i < len(self._cells) and not self._cells[i].isEnabled():
            i += dx * per + dy
        if 0 <= i < len(self._cells):
            self._tab_stop(self._cells[i])
            self._cells[i].setFocus(Qt.TabFocusReason)
            self.scroller.ensureWidgetVisible(self._cells[i], 0, 40)

    def _flow(self) -> None:
        if not self._cells:
            return
        width = self.content_width - 40  # the card's own padding
        cell = max(c.sizeHint().width() for c in self._cells)
        columns = max(1, min(4, (width + 20) // (cell + 20)))
        if columns == self._columns:
            return
        self._columns = columns
        for cell in self._cells:
            self.grid.removeWidget(cell)
        per = -(-len(self._cells) // columns)
        for i, cell in enumerate(self._cells):  # read down, then across, like a printed list
            self.grid.addWidget(cell, i % per, i // per)
        for c in range(4):
            self.grid.setColumnStretch(c, 1 if c < columns else 0)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._flow()

    # ---------- actions ----------

    def _edit(self, word: str, back_to: str = "") -> None:
        self._editing, self._focus = word, back_to
        self._fill()

    def _save(self, old: str, heard: str, meaning: str) -> None:
        self._editing, self._focus = "", heard if old else ""
        if not old:
            self.add.heard.clear()
            self.add.meaning.clear()
            self.add.heard.setFocus()
        self.word_saved.emit(old, heard, meaning)
        self.message.emit(f"From now on: “{heard}” becomes “{meaning}”", None)

    def _remove(self, word: str, meaning: str) -> None:
        rows = [r for r in self.mine.findChildren(_WordRow) if r.isVisible()]
        at = next(i for i, r in enumerate(rows) if r.word == word)
        near = rows[at + 1:at + 2] or rows[at - 1:at] if len(rows) > 1 else []
        self._focus = near[0].word if near else ""  # stay in the list, for removing several
        if not near:
            self.add.heard.setFocus(Qt.OtherFocusReason)
        self.word_removed.emit(word)
        self.message.emit(f"Removed “{word}”", lambda: self.word_saved.emit("", word, meaning))


def _empty_layout(layout) -> None:
    while (item := layout.takeAt(0)) is not None:
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()

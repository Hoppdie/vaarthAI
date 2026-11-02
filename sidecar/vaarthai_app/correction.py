"""Quick-correction dialog: fix a transcription, teach the glossary.

Opens as its own focusable glass window (the pill is WS_EX_NOACTIVATE and can
never take keyboard focus, so editing happens here). Enter saves, Esc closes.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout

from .widget import FONT_FAMILY, GlassFrame, apply_acrylic


_FIELD_QSS = (
    "QLineEdit { color: rgba(255,255,255,0.92); background: rgba(255,255,255,0.08);"
    " border: 1px solid rgba(255,255,255,0.16); border-radius: 9px; padding: 7px 10px;"
    " selection-background-color: rgba(255,69,58,0.55); }"
    "QLineEdit:focus { border-color: rgba(255,255,255,0.38); }"
)


class CorrectionDialog(GlassFrame):
    saved = Signal(str, str)  # heard, corrected

    def __init__(self):
        super().__init__(radius=16)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(340)

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 14, 16, 14)
        v.setSpacing(8)

        title = QLabel("Teach VaarthAI")
        f = QFont(FONT_FAMILY, 10)
        f.setWeight(QFont.DemiBold)
        title.setFont(f)
        title.setStyleSheet("color: rgba(255,255,255,0.92); background: transparent;")
        v.addWidget(title)

        def field(placeholder: str) -> QLineEdit:
            e = QLineEdit()
            e.setPlaceholderText(placeholder)
            e.setFont(QFont(FONT_FAMILY, 10))
            e.setStyleSheet(_FIELD_QSS)
            v.addWidget(e)
            return e

        self.heard = field("what it typed (or just the wrong word)")
        self.correct = field("what it should be")

        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel")
        save = QPushButton("Save")
        for b, accent in ((cancel, False), (save, True)):
            b.setCursor(Qt.PointingHandCursor)
            b.setFont(QFont(FONT_FAMILY, 9))
            color = "#30d158" if accent else "rgba(255,255,255,0.60)"
            border = "rgba(48,209,88,0.45)" if accent else "rgba(255,255,255,0.14)"
            bg = "rgba(48,209,88,0.12)" if accent else "rgba(255,255,255,0.07)"
            b.setStyleSheet(
                f"QPushButton {{ color: {color}; border: 1px solid {border};"
                f" border-radius: 11px; padding: 5px 16px; background: {bg}; }}"
                "QPushButton:hover { background: rgba(255,255,255,0.16); }"
            )
            row.addWidget(b)
        v.addLayout(row)

        hint = QLabel("Short pairs also teach the glossary · Enter = save · Esc = close")
        hint.setFont(QFont(FONT_FAMILY, 7))
        hint.setStyleSheet("color: rgba(255,255,255,0.38); background: transparent;")
        v.addWidget(hint)

        cancel.clicked.connect(self.close)
        save.clicked.connect(self._save)
        self.correct.returnPressed.connect(self._save)
        self.heard.returnPressed.connect(self.correct.setFocus)

    def open_for(self, heard_text: str, near_geometry) -> None:
        self.heard.setText(heard_text)
        self.correct.clear()
        self.adjustSize()
        # place just above the pill
        self.move(
            near_geometry.center().x() - self.width() // 2,
            max(10, near_geometry.top() - self.height() - 10),
        )
        self.show()
        self.raise_()
        self.activateWindow()
        self.correct.setFocus()

    def showEvent(self, e):
        super().showEvent(e)
        apply_acrylic(self.winId())

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)

    def _save(self) -> None:
        heard = self.heard.text().strip()
        corrected = self.correct.text().strip()
        if heard and corrected and heard.lower() != corrected.lower():
            self.saved.emit(heard, corrected)
        self.close()

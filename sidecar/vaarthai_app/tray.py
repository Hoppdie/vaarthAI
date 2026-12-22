"""System tray icon with pause/settings/quit."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon


def _make_icon(active: bool = True) -> QIcon:
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(28, 28, 32))
    p.setPen(QPen(QColor(255, 255, 255, 60), 2))
    p.drawEllipse(QRectF(4, 4, 56, 56))
    color = QColor(255, 255, 255) if active else QColor(255, 255, 255, 110)
    p.setPen(QPen(color, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(26, 14, 12, 20), 6, 6)
    path = QPainterPath()
    path.moveTo(20, 28)
    path.arcTo(QRectF(20, 18, 24, 24), 180, 180)
    p.drawPath(path)
    p.drawLine(32, 42, 32, 50)
    p.end()
    return QIcon(pm)


class Tray(QSystemTrayIcon):
    def __init__(self, on_open, on_pause, on_settings, on_quit, on_recordings=None, in_recordings=False,
                 parent=None):
        super().__init__(_make_icon(), parent)
        self.setToolTip("VaarthAI — local dictation")
        menu = QMenu()
        menu.addAction("Open VaarthAI").triggered.connect(on_open)
        self.activated.connect(lambda why: why == QSystemTrayIcon.DoubleClick and on_open())
        self.pause_action = menu.addAction("Pause dictation")
        self.pause_action.triggered.connect(on_pause)
        menu.addAction("Settings").triggered.connect(on_settings)
        if on_recordings:
            show = menu.addAction("Show the pill in screenshots and recordings")
            show.setCheckable(True)
            show.setChecked(in_recordings)
            show.toggled.connect(on_recordings)
        menu.addSeparator()
        menu.addAction("Quit VaarthAI").triggered.connect(on_quit)
        self._menu = menu  # setContextMenu doesn't take ownership; keep it alive
        self.setContextMenu(menu)

    def set_paused(self, paused: bool):
        self.pause_action.setText("Resume dictation" if paused else "Pause dictation")
        self.setIcon(_make_icon(active=not paused))

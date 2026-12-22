"""Line icons for the full window, painted like the ones on the pill.

Every glyph is drawn in a 20 x 20 box with one round-capped stroke, so they sit
together and scale to any size.
"""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen


def _poly(p: QPainter, *pts: tuple[float, float]) -> None:
    p.drawPolyline([QPointF(x, y) for x, y in pts])


def _home(p):
    _poly(p, (3, 9.5), (10, 3.5), (17, 9.5))
    _poly(p, (5, 8.5), (5, 16), (15, 16), (15, 8.5))
    # a mouth, not a door: this house is for speaking
    p.drawArc(QRectF(7.5, 8.6, 5, 4.4), 200 * 16, 140 * 16)


def _history(p):
    # stacked lines, newest longest, with a clock hand cutting the corner
    _poly(p, (3, 5), (12, 5))
    _poly(p, (3, 10), (8, 10))
    _poly(p, (3, 15), (7, 15))
    p.drawEllipse(QRectF(9.6, 8.6, 8, 8))
    _poly(p, (13.6, 10.6), (13.6, 12.8), (15.2, 13.6))


def _dictionary(p):
    p.drawRoundedRect(QRectF(4, 3, 12, 14), 2, 2)
    _poly(p, (7, 3), (7, 17))
    _poly(p, (9.8, 7), (13.4, 7))
    _poly(p, (9.8, 10.4), (12.4, 10.4))


def _settings(p):
    for y, knob in ((5, 13), (10, 7), (15, 11)):
        _poly(p, (3, y), (knob - 2.2, y))
        _poly(p, (knob + 2.2, y), (17, y))
        p.drawEllipse(QPointF(knob, y), 1.9, 1.9)


def _help(p):
    path = QPainterPath()
    path.addRoundedRect(QRectF(3, 3.5, 14, 10.5), 3, 3)
    p.drawPath(path)
    _poly(p, (7, 14), (7, 17), (10.4, 14))
    p.drawArc(QRectF(8.1, 5.6, 3.8, 3.6), -60 * 16, 230 * 16)
    p.drawPoint(QPointF(10, 11.6))


def _copy(p):
    p.drawRoundedRect(QRectF(7, 7, 9.5, 9.5), 2, 2)
    _poly(p, (12.8, 4.2), (12.8, 3.5), (3.5, 3.5), (3.5, 12.8), (4.2, 12.8))


def _pen(p):
    p.save()
    p.translate(10, 10)
    p.rotate(-45)
    body = QPainterPath()
    body.moveTo(-8.5, 0)
    body.lineTo(-5, -2.6)
    body.lineTo(7, -2.6)
    body.lineTo(7, 2.6)
    body.lineTo(-5, 2.6)
    body.closeSubpath()
    p.drawPath(body)
    _poly(p, (4.2, -2.6), (4.2, 2.6))
    p.restore()


def _trash(p):
    _poly(p, (3.8, 5.6), (16.2, 5.6))
    _poly(p, (7.6, 5.4), (7.6, 3.4), (12.4, 3.4), (12.4, 5.4))
    _poly(p, (5.4, 5.8), (6.2, 16.6), (13.8, 16.6), (14.6, 5.8))


def _search(p):
    p.drawEllipse(QRectF(3.5, 3.5, 9.5, 9.5))
    _poly(p, (11.8, 11.8), (16.5, 16.5))


def _check(p):
    _poly(p, (4, 10.5), (8.2, 14.6), (16, 5.8))


def _todo(p):
    p.drawEllipse(QRectF(3, 3, 14, 14))


def _done(p):
    p.drawEllipse(QRectF(2.6, 2.6, 14.8, 14.8))
    _poly(p, (6.4, 10.3), (9, 12.9), (13.8, 7.4))


def _close(p):
    _poly(p, (5, 5), (15, 15))
    _poly(p, (15, 5), (5, 15))


def _folder(p):
    _poly(p, (3, 15.5), (3, 4.5), (8, 4.5), (9.8, 6.8), (17, 6.8), (17, 15.5), (3, 15.5))


def _outward(p):
    """Opens outside VaarthAI."""
    _poly(p, (8, 4.5), (4, 4.5), (4, 16), (15.5, 16), (15.5, 12))
    _poly(p, (11.5, 3.8), (16.2, 3.8), (16.2, 8.5))
    _poly(p, (16, 4), (9.5, 10.5))


def _refresh(p):
    p.drawArc(QRectF(4, 4, 12, 12), 60 * 16, 280 * 16)
    _poly(p, (12.4, 1.8), (13.2, 5), (10, 6))


def _pause(p):
    _poly(p, (7, 4.5), (7, 15.5))
    _poly(p, (13, 4.5), (13, 15.5))


def _play(p):
    _poly(p, (6.5, 4.2), (15.5, 10), (6.5, 15.8), (6.5, 4.2))


def _mic(p):
    p.drawRoundedRect(QRectF(7.4, 2.8, 5.2, 9), 2.6, 2.6)
    p.drawArc(QRectF(4.6, 5.2, 10.8, 9.4), 180 * 16, 180 * 16)
    _poly(p, (10, 14.8), (10, 17.4))


def _alert(p):
    _poly(p, (10, 3.4), (17.2, 16.2), (2.8, 16.2), (10, 3.4))
    _poly(p, (10, 8.2), (10, 11.6))
    p.drawPoint(QPointF(10, 13.8))


def _lock(p):
    p.drawRoundedRect(QRectF(4.5, 9, 11, 8), 2, 2)
    p.drawArc(QRectF(6.6, 3.4, 6.8, 9), 0, 180 * 16)


def _arrow(p):
    _poly(p, (3.5, 10), (16.5, 10))
    _poly(p, (12, 5.8), (16.5, 10), (12, 14.2))


def _down(p):
    _poly(p, (5.5, 8), (10, 12.5), (14.5, 8))


def _expand(p):
    """For the pill: open the full window."""
    _poly(p, (11.5, 4), (16, 4), (16, 8.5))
    _poly(p, (8.5, 16), (4, 16), (4, 11.5))
    _poly(p, (15.7, 4.3), (11.4, 8.6))
    _poly(p, (4.3, 15.7), (8.6, 11.4))


def _collapse(p):
    """The reverse of expand: two corners pulling together."""
    _poly(p, (12, 4), (12, 8), (16, 8))
    _poly(p, (8, 16), (8, 12), (4, 12))
    _poly(p, (12.3, 7.7), (16.4, 3.6))
    _poly(p, (7.7, 12.3), (3.6, 16.4))


_GLYPHS = {
    "home": _home, "history": _history, "dictionary": _dictionary, "settings": _settings, "help": _help,
    "copy": _copy, "pen": _pen, "trash": _trash, "search": _search, "check": _check, "todo": _todo,
    "done": _done, "close": _close, "folder": _folder, "outward": _outward, "refresh": _refresh, "pause": _pause,
    "play": _play, "mic": _mic, "alert": _alert, "lock": _lock, "arrow": _arrow, "down": _down,
    "expand": _expand, "collapse": _collapse,
}


def draw(p: QPainter, name: str, box: QRectF, color: QColor, stroke: float = 1.5) -> None:
    """Paint icon `name` centred in `box`."""
    side = min(box.width(), box.height())
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(box.center().x() - side / 2, box.center().y() - side / 2)
    p.scale(side / 20, side / 20)
    p.setPen(QPen(color, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    _GLYPHS[name](p)
    p.restore()

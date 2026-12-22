"""The full window: an ordinary, opaque, resizable Windows window.

    from .window import FullWindow      the window: signals out, methods in
    from .window.bridge import connect  wires it to the controller, hook and pill
"""

from .full_window import FullWindow

__all__ = ["FullWindow"]

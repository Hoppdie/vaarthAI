"""VaarthAI app entry: python -m vaarthai_app"""

import sys

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

from . import instance, log
from .controller import Controller
from .hotkey_hook import KeyboardHook, parse_binding
from .settings import DEFAULTS, Settings
from .tray import Tray, _make_icon
from .widget import GlassWindow
from .window import FullWindow
from .window.bridge import connect
from .window.dialogs import FixDialog
from .window.problems import explain, not_typed_short


class Relay(QObject):
    """Things that happen on other threads; only a QObject's method is moved to the UI thread."""

    started_again = Signal()  # VaarthAI was started while already running

    def __init__(self):
        super().__init__()
        self.win = self.full = None

    def on_error(self, raw: str) -> None:
        self.win.show_error(*explain(raw))

    def on_refused(self, why: str) -> None:
        if why == "cancel":
            self.relabel()
            return
        note = {"typing": "Add Ctrl or Alt to that key", "unsupported": "That key can’t be used"}[why]
        self.win.show_note(note)
        self.full.show_note(note)


def prettify(code: str) -> str:
    return (
        code.replace("ControlRight", "Right Ctrl").replace("ControlLeft", "Left Ctrl")
        .replace("AltRight", "Right Alt").replace("AltLeft", "Left Alt")
        .replace("ShiftRight", "Right Shift").replace("ShiftLeft", "Left Shift")
        .replace("Key", "").replace("Digit", "")
    )


def main() -> None:
    import ctypes

    log.install()
    relay = Relay()
    if not instance.first(relay.started_again.emit):
        sys.exit(0)

    # own taskbar button and icon instead of Python's
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VaarthAI.VaarthAI")
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("VaarthAI")

    cfg = Settings.load()
    if parse_binding(cfg.hotkey) is None:  # hand-edited to something that isn't a key
        cfg.hotkey = DEFAULTS["hotkey"]
    win = GlassWindow()
    ctl = Controller(cfg)

    # ---- controller -> widget ----
    ctl.state_changed.connect(win.set_state)
    ctl.level.connect(win.wave.set_level)
    ctl.result.connect(win.show_result)
    ctl.undelivered.connect(lambda entry, why: win.show_undelivered(entry.text, *not_typed_short(why)))
    relay.win = win
    ctl.error.connect(relay.on_error)
    ctl.ready.connect(win.set_ready_hint)
    ctl.latched_changed.connect(win.set_latched)
    ctl.paused_changed.connect(win.set_paused)

    # ---- hotkey hook (hook thread -> controller signal) ----
    # Hook thread -> Qt thread via signal (QTimer.singleShot from a foreign
    # thread never fires — that bug made rebinding appear dead).
    hook = KeyboardHook(
        cfg.hotkey, on_hotkey=ctl.on_hotkey, on_captured=ctl.hotkey_captured.emit,
        on_error=ctl.hotkey_failed.emit, on_chord=ctl.on_chord, on_refused=ctl.hotkey_refused.emit,
    )
    ctl.hook = hook
    ctl.hotkey_failed.connect(win.set_hotkey_error)
    ctl.hotkey_refused.connect(relay.on_refused)

    def on_captured_mainthread(binding: str) -> None:
        if hook.rebind(binding):
            cfg.hotkey = binding
            ctl.save_settings()
        win.set_hotkey_label(prettify(cfg.hotkey))

    ctl.hotkey_captured.connect(on_captured_mainthread)
    hook.start()

    # ---- widget -> controller ----
    win.flag_clicked.connect(ctl.flag_last)
    win.pause_toggled.connect(ctl.toggle_pause)
    win.autopause_toggled.connect(lambda v: (setattr(cfg, "auto_pause_fullscreen", v), ctl.save_settings()))
    win.logging_toggled.connect(ctl.set_logging)

    def save_position(x: int, y: int) -> None:
        cfg.pill_x, cfg.pill_y = x, y
        ctl.save_settings()

    win.moved.connect(save_position)
    win.restore_position(cfg.pill_x, cfg.pill_y)

    # ---- correct a word: the same dialog as in the full window ----
    def open_fix() -> None:
        entry = ctl.last_entry
        if entry is None:
            return
        # win holds it: a window without a parent dies with its last Python reference
        win.fix_dialog = dialog = FixDialog(None, entry.id, entry.text, entry.saved)
        dialog.submitted.connect(lambda uid, typed, fixed, learn: ctl.teach(typed, fixed, uid, learn))
        dialog.open()

    win.edit_requested.connect(open_fix)
    win.copy_requested.connect(
        lambda: ctl.last_entry and app.clipboard().setText(ctl.last_entry.text)
    )
    ctl.taught.connect(win.show_note)

    win.bind_requested.connect(hook.capture_next)
    win.bind_cancelled.connect(hook.cancel_capture)
    win.quit_requested.connect(app.quit)
    win.set_hotkey_label(prettify(cfg.hotkey))
    win.autopause.set_checked(cfg.auto_pause_fullscreen)
    win.logging.set_checked(cfg.logging_enabled)

    # ---- full window ----
    full = FullWindow()
    full.setWindowIcon(_make_icon())
    connect(full, win, ctl, cfg, hook, prettify)
    full.quit_requested.connect(app.quit)

    def open_full() -> None:
        full.open(near=win.frameGeometry())

    win.open_full_requested.connect(open_full)
    relay.full = full
    relay.relabel = lambda: [w.set_hotkey_label(prettify(cfg.hotkey)) for w in (win, full)]
    relay.started_again.connect(open_full)

    def show_in_recordings(on: bool) -> None:
        cfg.show_in_recordings = on
        ctl.save_settings()
        win.set_show_in_recordings(on)

    win.set_show_in_recordings(cfg.show_in_recordings)

    # ---- tray ----
    tray = Tray(
        on_open=open_full,
        on_pause=ctl.toggle_pause,
        on_settings=lambda: (win.show(), win.toggle_settings() if not win.settings_open else None),
        on_quit=app.quit,
        on_recordings=show_in_recordings,
        in_recordings=cfg.show_in_recordings,
        parent=win,
    )
    ctl.paused_changed.connect(tray.set_paused)
    tray.show()

    app.aboutToQuit.connect(ctl.save_settings_quietly)  # a last try, if a save failed earlier
    win.show()
    if not cfg.welcomed:  # first start: show how it works, instead of only a small pill
        cfg.welcomed = True
        ctl.save_settings()
        open_full()
    ctl.start_engine()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

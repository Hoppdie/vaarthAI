"""VaarthAI app entry: python -m vaarthai_app"""

import sys

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

from .controller import Controller
from .correction import CorrectionDialog
from .hotkey_hook import KeyboardHook
from .inject import NotTyped
from .settings import Settings
from .tray import Tray
from .widget import GlassWindow


def prettify(code: str) -> str:
    return (
        code.replace("ControlRight", "Right Ctrl").replace("ControlLeft", "Left Ctrl")
        .replace("AltRight", "Right Alt").replace("AltLeft", "Left Alt")
        .replace("ShiftRight", "Right Shift").replace("ShiftLeft", "Left Shift")
        .replace("Key", "").replace("Digit", "")
    )


def main() -> None:
    # Single-instance guard: a second launch exits instead of stacking widgets.
    import ctypes

    # use_last_error: a bare GetLastError() call can see an error code already
    # clobbered by ctypes' own Win32 calls in between
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW(None, False, "VaarthAI-single-instance")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        print("VaarthAI is already running (check the tray).")
        sys.exit(0)

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("VaarthAI")

    cfg = Settings.load()
    win = GlassWindow()
    ctl = Controller(cfg)

    # ---- controller -> widget ----
    ctl.state_changed.connect(win.set_state)
    ctl.level.connect(win.wave.set_level)
    ctl.result.connect(win.show_result)
    ctl.error.connect(win.show_error)
    ctl.undelivered.connect(
        lambda _entry, why: win.show_error(f"Not typed: {NotTyped.MESSAGES[why]}")
    )
    ctl.ready.connect(win.set_ready_hint)
    ctl.latched_changed.connect(win.set_latched)
    ctl.paused_changed.connect(win.set_paused)

    # ---- hotkey hook (hook thread -> controller signal) ----
    # Hook thread -> Qt thread via signal (QTimer.singleShot from a foreign
    # thread never fires — that bug made rebinding appear dead).
    hook = KeyboardHook(
        cfg.hotkey, on_hotkey=ctl.on_hotkey, on_captured=ctl.hotkey_captured.emit,
        on_error=ctl.hotkey_failed.emit, on_chord=ctl.on_chord,
    )
    ctl.hook = hook
    ctl.hotkey_failed.connect(win.set_hotkey_error)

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

    # ---- teach: fix the last result -> glossary + training data ----
    teach = CorrectionDialog()
    teaching = {"id": None}

    def open_teach() -> None:
        entry = ctl.last_entry
        if entry is None:
            return
        teaching["id"] = entry.id  # dictating while the dialog is open must not move the fix
        teach.open_for(entry.text, QRect(win.mapToGlobal(win.pill.pos()), win.pill.size()))

    win.edit_requested.connect(open_teach)
    teach.saved.connect(lambda heard, fixed: ctl.teach(heard, fixed, teaching["id"]))
    ctl.taught.connect(win.show_note)

    win.bind_requested.connect(hook.capture_next)
    win.bind_cancelled.connect(hook.cancel_capture)
    win.quit_requested.connect(app.quit)
    win.set_hotkey_label(prettify(cfg.hotkey))
    win.autopause.set_checked(cfg.auto_pause_fullscreen)
    win.logging.set_checked(cfg.logging_enabled)

    # ---- tray ----
    tray = Tray(
        on_pause=ctl.toggle_pause,
        on_settings=lambda: (win.show(), win.toggle_settings() if not win.settings_open else None),
        on_quit=app.quit,
        parent=win,
    )
    ctl.paused_changed.connect(tray.set_paused)
    tray.show()

    win.show()
    ctl.start_engine()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

"""VaarthAI app entry: python -m vaarthai_app"""

import sys

from PySide6.QtWidgets import QApplication

from .controller import Controller
from .hotkey_hook import KeyboardHook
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
    ctl.ready.connect(win.set_ready_hint)
    ctl.latched_changed.connect(win.set_latched)
    ctl.paused_changed.connect(win.set_paused)

    # ---- hotkey hook (hook thread -> controller signal) ----
    binding_state = {"capturing": False}
    hook = KeyboardHook(cfg.hotkey, on_hotkey=ctl.on_hotkey)

    def on_captured(binding: str) -> None:
        binding_state["capturing"] = False
        if hook.rebind(binding):
            cfg.hotkey = binding
            cfg.save()
        # marshal UI update onto the Qt thread
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, lambda: win.set_hotkey_label(prettify(cfg.hotkey)))

    hook._on_captured = on_captured
    hook.start()

    # ---- widget -> controller ----
    win.flag_clicked.connect(ctl.flag_last)
    win.pause_toggled.connect(lambda: ctl.set_paused(not ctl.paused))
    win.autopause_toggled.connect(lambda v: (setattr(cfg, "auto_pause_fullscreen", v), cfg.save()))

    def start_capture() -> None:
        binding_state["capturing"] = True
        hook.capture_next()

    win.bind_requested.connect(start_capture)
    win.set_hotkey_label(prettify(cfg.hotkey))
    win.autopause.set_checked(cfg.auto_pause_fullscreen)

    # ---- tray ----
    tray = Tray(
        on_pause=lambda: ctl.set_paused(not ctl.paused),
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

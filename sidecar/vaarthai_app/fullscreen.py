"""Detect true fullscreen apps (games/video) for auto-pause.

Uses SHQueryUserNotificationState — the canonical Windows API for this.
A merely maximized window returns ACCEPTS_NOTIFICATIONS; only real fullscreen
(D3D exclusive, presentation mode, fullscreen browser/video) returns busy states.
A naive GetWindowRect-vs-monitor check wrongly fires for every maximized window.
"""

import ctypes

shell32 = ctypes.windll.shell32

# QUERY_USER_NOTIFICATION_STATE values that mean "a fullscreen app is up"
QUNS_BUSY = 2                       # fullscreen window (F11 browser, borderless game)
QUNS_RUNNING_D3D_FULL_SCREEN = 3    # exclusive-mode Direct3D game
QUNS_PRESENTATION_MODE = 4          # projector/presentation mode
_FULLSCREEN_STATES = {QUNS_BUSY, QUNS_RUNNING_D3D_FULL_SCREEN, QUNS_PRESENTATION_MODE}


def foreground_is_fullscreen() -> bool:
    state = ctypes.c_int(0)
    if shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:  # S_OK == 0
        return False
    return state.value in _FULLSCREEN_STATES

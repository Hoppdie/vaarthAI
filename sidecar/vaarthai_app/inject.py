"""Type text into the focused control via WM_CHAR messages.

On Windows 11 with Smart App Control (seen on build 26200.x) the OS silently swallows ALL
synthetic input — SendInput and keybd_event return success but deliver
nothing, for unicode AND virtual-key events alike. Direct window messages
still work, so we locate the focused control with GetGUIThreadInfo and
post WM_CHAR per UTF-16 unit. Works in classic edit controls, Qt, Win32,
Chromium fields; games reading raw input won't see it (acceptable).
"""

import ctypes
import ctypes.wintypes as wt
import time

user32 = ctypes.windll.user32

WM_CHAR = 0x0102


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("flags", wt.DWORD),
        ("hwndActive", wt.HWND),
        ("hwndFocus", wt.HWND),
        ("hwndCapture", wt.HWND),
        ("hwndMenuOwner", wt.HWND),
        ("hwndMoveSize", wt.HWND),
        ("hwndCaret", wt.HWND),
        ("rcCaret", wt.RECT),
    ]


def focused_control() -> int:
    """HWND of the control with keyboard focus in the foreground window."""
    fg = user32.GetForegroundWindow()
    if not fg:
        return 0
    tid = user32.GetWindowThreadProcessId(fg, None)
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if user32.GetGUIThreadInfo(tid, ctypes.byref(info)):
        return info.hwndFocus or info.hwndActive or fg
    return fg


def type_text(text: str, chunk: int = 32, delay_s: float = 0.004) -> None:
    hwnd = focused_control()
    if not hwnd:
        raise RuntimeError("no focused window to type into")
    units = text.encode("utf-16-le")
    # post per UTF-16 code unit (surrogate pairs arrive as two WM_CHARs, which
    # Windows edit controls reassemble)
    sent = 0
    for i in range(0, len(units), 2):
        cu = units[i] | (units[i + 1] << 8)
        if not user32.PostMessageW(hwnd, WM_CHAR, cu, 1):
            raise RuntimeError("PostMessage failed (window gone?)")
        sent += 1
        if sent % chunk == 0:
            time.sleep(delay_s)

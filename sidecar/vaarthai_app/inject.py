"""Type text into the focused control via WM_CHAR messages.

On Windows 11 with Smart App Control (seen on build 26200.x) the OS silently swallows ALL
synthetic input — SendInput and keybd_event return success but deliver
nothing, for unicode AND virtual-key events alike. Direct window messages
still work, so we locate the focused control with GetGUIThreadInfo and
post WM_CHAR per UTF-16 unit. Works in classic edit controls, Qt, Win32,
Chromium fields; games reading raw input won't see it (acceptable).

Text must never land somewhere the speaker didn't mean: type_text() refuses
when the window or text box changed since they stopped talking, and in password
boxes. Both are checked again as typing goes on.
"""

import ctypes
import ctypes.wintypes as wt
import re
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.GetForegroundWindow.restype = wt.HWND
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.IsWindow.argtypes = [wt.HWND]

WM_CHAR = 0x0102
GWL_STYLE, ES_PASSWORD = -16, 0x0020
ERROR_ACCESS_DENIED = 5


class NotTyped(RuntimeError):
    """The text was not typed (or not all of it). `reason` is one of
    moved | password | admin | nowhere | stopped | key | partly; the message is for people."""

    MESSAGES = {
        "moved": "you switched windows, so nothing was typed there",
        "password": "this is a password box",
        "admin": "this app is running as administrator",
        "nowhere": "no text box is selected",
        "stopped": "dictation was paused",
        "key": "another key was pressed while dictating",
        "partly": "typing stopped part of the way through",
    }

    def __init__(self, reason: str):
        super().__init__(self.MESSAGES[reason])
        self.reason = reason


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


def foreground_window() -> int:
    """HWND of the window the user is working in (0 if none, e.g. locked)."""
    return user32.GetForegroundWindow() or 0


def focused_control() -> int:
    """HWND of the control with keyboard focus in the foreground window."""
    fg = foreground_window()
    if not fg:
        return 0
    tid = user32.GetWindowThreadProcessId(fg, None)
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if user32.GetGUIThreadInfo(tid, ctypes.byref(info)):
        return info.hwndFocus or info.hwndActive or fg
    return fg


def is_password_box(hwnd: int) -> bool:
    """Classic Windows password fields, then (browsers, modern apps) whatever
    the accessibility layer says about the focused element."""
    name = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, name, 64)
    if "edit" in name.value.lower() and user32.GetWindowLongW(hwnd, GWL_STYLE) & ES_PASSWORD:
        return True
    from .uia import focused_is_password

    return focused_is_password()


def clean(text: str) -> str:
    """Control characters act as keys: a newline would press Enter and could
    send a message or run a command, so dictated text never contains one."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+", " ", text)


def type_text(text: str, target: int | None = None, focus: int | None = None, allowed=lambda: True,
              chunk: int = 32, delay_s: float = 0.004) -> None:
    """Type into the focused control, or raise NotTyped.

    target, focus: the window and the control in it that had the keyboard when
    the user finished speaking. A web page is one control, whatever box is used.
    allowed: checked as typing goes on, so Pause stops it.
    """
    hwnd = focused_control()
    if not hwnd:
        raise NotTyped("nowhere")
    units = clean(text).encode("utf-16-le")
    # post per UTF-16 code unit (surrogate pairs arrive as two WM_CHARs, which
    # Windows edit controls reassemble)
    sent = 0
    try:
        for i in range(0, len(units), 2):
            if sent % chunk == 0:
                if sent:
                    time.sleep(delay_s)
                if not allowed():
                    raise NotTyped("stopped")
                if target is not None and foreground_window() != target:
                    raise NotTyped("moved")
                if focused_control() != (focus or hwnd):
                    raise NotTyped("moved")
                if is_password_box(hwnd):
                    raise NotTyped("password")
            _post(hwnd, units[i] | (units[i + 1] << 8))
            sent += 1
    except NotTyped as e:
        if sent:  # "nothing was typed" would have people paste it all a second time
            raise NotTyped("partly") from e
        raise


def _post(hwnd: int, unit: int) -> None:
    """One character. A busy app can have a full message queue for a moment;
    giving up at once would cut the sentence off in the middle."""
    for attempt in range(40):
        if user32.PostMessageW(hwnd, WM_CHAR, unit, 1):
            return
        if ctypes.get_last_error() == ERROR_ACCESS_DENIED:
            raise NotTyped("admin")
        if not user32.IsWindow(hwnd):
            break
        time.sleep(0.05)
    raise NotTyped("nowhere")

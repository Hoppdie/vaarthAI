"""Global hotkey via WH_KEYBOARD_LL (ctypes). Port of the Rust hook.

True key-down/key-up for any key including bare modifiers (Right Ctrl),
left/right distinction, auto-repeat filtering, and capture mode for
Discord-style rebinding. Runs its own thread with a Win32 message loop.
"""

import ctypes
import ctypes.wintypes as wt
import threading

user32 = ctypes.windll.user32

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0104, 0x0105

MOD_CTRL, MOD_ALT, MOD_SHIFT = 1, 2, 4

VK_NAMES = {
    0xA3: "ControlRight", 0xA2: "ControlLeft",
    0xA5: "AltRight", 0xA4: "AltLeft",
    0xA1: "ShiftRight", 0xA0: "ShiftLeft",
    0x20: "Space", 0x14: "CapsLock", 0x91: "ScrollLock", 0x13: "Pause",
    0x2D: "Insert", 0x24: "Home", 0x23: "End", 0x21: "PageUp", 0x22: "PageDown",
    **{0x70 + i: f"F{i + 1}" for i in range(12)},
    0x6B: "NumpadAdd", 0x6D: "NumpadSubtract", 0x6A: "NumpadMultiply", 0x6F: "NumpadDivide",
    0x60: "Numpad0",
    **{0x41 + i: f"Key{chr(65 + i)}" for i in range(26)},
    **{0x30 + i: f"Digit{i}" for i in range(10)},
}
NAME_VKS = {v: k for k, v in VK_NAMES.items()}
MODIFIER_VKS = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C}


def parse_binding(s: str) -> tuple[int, int] | None:
    """'ControlRight' or 'Ctrl+Alt+KeyV' -> (vk, required_mods)."""
    mods, vk = 0, None
    for part in (p.strip() for p in s.split("+")):
        low = part.lower()
        if low in ("ctrl", "control"):
            mods |= MOD_CTRL
        elif low == "alt":
            mods |= MOD_ALT
        elif low == "shift":
            mods |= MOD_SHIFT
        else:
            vk = NAME_VKS.get(part)
    return (vk, mods) if vk is not None else None


def _mods_down() -> int:
    down = lambda vk: user32.GetAsyncKeyState(vk) & 0x8000 != 0
    return (MOD_CTRL * down(0x11)) | (MOD_ALT * down(0x12)) | (MOD_SHIFT * down(0x10))


class KeyboardHook:
    """on_hotkey(pressed: bool) fires on the hook thread — marshal to Qt yourself."""

    def __init__(self, binding: str, on_hotkey, on_captured=None):
        parsed = parse_binding(binding)
        if not parsed:
            parsed = (0xA3, 0)  # fall back to Right Ctrl
        self._vk, self._mods = parsed
        self._on_hotkey = on_hotkey
        self._on_captured = on_captured
        self._held = False
        self._capturing = False
        self._hook = None
        # keep a reference so the C callback is never garbage-collected
        HOOKPROC = ctypes.CFUNCTYPE(wt.LPARAM, ctypes.c_int, wt.WPARAM, wt.LPARAM)
        self._proc = HOOKPROC(self._hook_proc)

    def rebind(self, binding: str) -> bool:
        parsed = parse_binding(binding)
        if not parsed:
            return False
        self._vk, self._mods = parsed
        self._held = False
        return True

    def capture_next(self) -> None:
        self._capturing = True

    def cancel_capture(self) -> None:
        self._capturing = False

    def _capture_binding(self, vk: int) -> str | None:
        name = VK_NAMES.get(vk)
        if not name:
            return None
        if vk in MODIFIER_VKS:
            return name
        held = _mods_down()
        parts = []
        if held & MOD_CTRL:
            parts.append("Ctrl")
        if held & MOD_ALT:
            parts.append("Alt")
        if held & MOD_SHIFT:
            parts.append("Shift")
        parts.append(name)
        return "+".join(parts)

    def _hook_proc(self, code, wparam, lparam):
        if code >= 0:
            vk = ctypes.cast(lparam, ctypes.POINTER(wt.DWORD))[0]
            is_down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            is_up = wparam in (WM_KEYUP, WM_SYSKEYUP)

            if self._capturing and is_down:
                binding = self._capture_binding(vk)
                if binding:
                    self._capturing = False
                    if self._on_captured:
                        self._on_captured(binding)
                    return 1  # swallow the captured press

            if vk == self._vk:
                if is_down and (_mods_down() & self._mods) == self._mods:
                    if not self._held:
                        self._held = True
                        self._on_hotkey(True)
                elif is_up and self._held:
                    self._held = False
                    self._on_hotkey(False)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="kbd-hook").start()

    def _run(self) -> None:
        self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
        if not self._hook:
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

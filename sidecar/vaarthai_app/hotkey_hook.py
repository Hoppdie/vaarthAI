"""Global hotkey via Raw Input (WM_INPUT) — replaces the WH_KEYBOARD_LL hook.

Why: a low-level hook sits IN the system input path; when Python can't service
it instantly (GIL held during model load/transcribe) every keystroke on the
machine stalls, and a stuck capture flag could swallow all typing system-wide.
Raw Input only OBSERVES the keyboard on a message-only window: it cannot
delay, block, or eat anyone's keystrokes, ever.

Tradeoff: capture-for-rebind can't suppress the pressed key (harmless).
Public API: KeyboardHook(binding, on_hotkey, on_captured, on_error, on_chord, on_refused),
start()/rebind()/capture_next()/cancel_capture()/key_is_down()/release_lost(),
parse_binding().
"""

import ctypes
import ctypes.wintypes as wt
import threading

user32 = ctypes.windll.user32

WM_INPUT = 0x00FF
RIM_TYPEKEYBOARD = 1
RI_KEY_BREAK = 0x01
RI_KEY_E0 = 0x02
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
HWND_MESSAGE = -3
VK_PACKET = 0xE7
VK_ESCAPE = 0x1B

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
_SPOILED = -1  # capture: the held modifier was used with an unsupported key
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


# ---- raw input structures ----

class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT),
                ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", wt.DWORD), ("dwSize", wt.DWORD),
                ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", wt.USHORT), ("Flags", wt.USHORT),
                ("Reserved", wt.USHORT), ("VKey", wt.USHORT),
                ("Message", wt.UINT), ("ExtraInformation", wt.ULONG)]


class RAWINPUT(ctypes.Structure):
    _fields_ = [("header", RAWINPUTHEADER), ("keyboard", RAWKEYBOARD)]


WNDPROC = ctypes.WINFUNCTYPE(wt.LPARAM, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HANDLE),
        ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE),
        ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR),
    ]


def _normalize_vk(vk: int, flags: int, make_code: int) -> int:
    """Map generic VKs to sided ones (Right Ctrl vs Left Ctrl, etc.)."""
    e0 = bool(flags & RI_KEY_E0)
    if vk == 0x11:  # VK_CONTROL
        return 0xA3 if e0 else 0xA2
    if vk == 0x12:  # VK_MENU
        return 0xA5 if e0 else 0xA4
    if vk == 0x10:  # VK_SHIFT
        return 0xA1 if make_code == 0x36 else 0xA0
    return vk


class KeyboardHook:
    """on_hotkey(pressed: bool) fires on the raw-input thread — marshal to Qt yourself."""

    def __init__(self, binding: str, on_hotkey, on_captured=None, on_error=None, on_chord=None,
                 on_refused=None):
        self._vk, self._mods = parse_binding(binding) or (0xA3, 0)
        self._on_hotkey = on_hotkey
        self._on_captured = on_captured
        self._on_error = on_error  # on_error(message) if the hotkey can't be registered
        # on_chord(): another key was pressed while a bare-modifier hotkey is held,
        # so this is a shortcut like Ctrl+C and not dictation
        self._on_chord = on_chord
        self._on_refused = on_refused  # on_refused("cancel" | "typing" | "unsupported") while capturing
        self._held = False
        self._capturing = False
        self._capture_mod: int | None = None  # first modifier pressed while capturing
        self._ignore_until_up: int | None = None  # just-bound key, still held down
        self._proc_ref = None  # keep WNDPROC alive

    def rebind(self, binding: str) -> bool:
        parsed = parse_binding(binding)
        if not parsed:
            return False
        self._vk, self._mods = parsed
        self._held = False
        return True

    def key_is_down(self) -> bool:
        """Physical state of the hotkey. Windows sends no key-up when the screen
        locks or a UAC prompt appears, so "held" can outlive the real press."""
        return bool(user32.GetAsyncKeyState(self._vk) & 0x8000)

    def release_lost(self) -> None:
        """The key-up never arrived; without this the next press looks like a repeat."""
        self._held = False

    def capture_next(self) -> None:
        self._capture_mod = None
        self._capturing = True

    def cancel_capture(self) -> None:
        self._capturing = False
        self._capture_mod = None

    def _capture_step(self, vk: int, is_down: bool) -> str | None:
        """Feed one key event while capturing; returns the binding once decided.

        A modifier alone binds on RELEASE (Right Ctrl tapped by itself); a
        normal key binds on press together with whatever modifiers are held
        (Ctrl+Alt+V). Binding modifiers on press made combos impossible: the
        Ctrl of Ctrl+Alt+V was captured before V was ever pressed.
        """
        name = VK_NAMES.get(vk)
        if vk in MODIFIER_VKS:
            if is_down:
                if self._capture_mod is None and name:  # the Windows key can't be bound
                    self._capture_mod = vk
                return None
            if vk == self._capture_mod:
                return name
            if self._capture_mod == _SPOILED:
                self._capture_mod = None
            return None
        if not is_down:
            return None
        held = _mods_down()
        if vk == VK_ESCAPE and not held:
            self.cancel_capture()
            self._refuse("cancel")
            return None
        if name and held in (0, MOD_SHIFT) and name.startswith(("Key", "Digit", "Space", "Numpad")):
            self._refuse("typing")  # every "a" (or "A") typed anywhere would open the microphone
            return None
        if not name:
            self._refuse("unsupported")
            # Ctrl + a key we can't bind: its release must not bind plain Ctrl
            if self._capture_mod is not None:
                self._capture_mod = _SPOILED
            return None
        parts = [p for m, p in ((MOD_CTRL, "Ctrl"), (MOD_ALT, "Alt"), (MOD_SHIFT, "Shift")) if held & m]
        parts.append(name)
        return "+".join(parts)

    def _refuse(self, why: str) -> None:
        if self._on_refused:
            self._on_refused(why)

    def _on_key(self, vk: int, is_down: bool) -> None:
        try:
            if vk == VK_PACKET:  # synthetic unicode events, never a hotkey
                return
            if vk == self._ignore_until_up:
                if not is_down:
                    self._ignore_until_up = None
                return
            if self._capturing:
                binding = self._capture_step(vk, is_down)
                if binding:
                    self._capturing = False
                    self._capture_mod = None
                    if is_down:  # its auto-repeat must not trigger the new binding
                        self._ignore_until_up = vk
                    if self._on_captured:
                        self._on_captured(binding)
                return
            if vk == self._vk:
                if is_down and (_mods_down() & self._mods) == self._mods:
                    if not self._held:
                        self._held = True
                        self._on_hotkey(True)
                elif not is_down and self._held:
                    self._held = False
                    self._on_hotkey(False)
            elif is_down and self._held and self._vk in MODIFIER_VKS and self._on_chord:
                self._on_chord()
        except Exception:
            # never let an exception poison the input thread
            self._capturing = False

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_INPUT:
            size = wt.UINT(ctypes.sizeof(RAWINPUT))
            raw = RAWINPUT()
            got = user32.GetRawInputData(
                lparam, RID_INPUT, ctypes.byref(raw), ctypes.byref(size),
                ctypes.sizeof(RAWINPUTHEADER),
            )
            if got and got != 0xFFFFFFFF and raw.header.dwType == RIM_TYPEKEYBOARD:
                kb = raw.keyboard
                if kb.VKey not in (0, 0xFF):
                    vk = _normalize_vk(kb.VKey, kb.Flags, kb.MakeCode)
                    self._on_key(vk, not (kb.Flags & RI_KEY_BREAK))
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="rawinput").start()

    def _fail(self, message: str) -> None:
        # used to fail silently, leaving a dead hotkey and no explanation
        if self._on_error:
            self._on_error(message)

    def _run(self) -> None:
        # explicit 64-bit-safe signatures (default int conversion truncates handles)
        kernel32 = ctypes.windll.kernel32
        kernel32.GetModuleHandleW.restype = wt.HINSTANCE
        user32.CreateWindowExW.restype = wt.HWND
        user32.CreateWindowExW.argtypes = [
            wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
        ]
        user32.DefWindowProcW.restype = wt.LPARAM
        user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        # UINT restype so the (UINT)-1 error return actually equals 0xFFFFFFFF
        user32.GetRawInputData.restype = wt.UINT
        user32.GetRawInputData.argtypes = [
            wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT,
        ]

        self._proc_ref = WNDPROC(self._wnd_proc)
        cls = WNDCLASSW()
        cls.lpfnWndProc = self._proc_ref
        cls.lpszClassName = "VaarthAIRawInput"
        cls.hInstance = kernel32.GetModuleHandleW(None)
        user32.RegisterClassW(ctypes.byref(cls))
        hwnd = user32.CreateWindowExW(
            0, cls.lpszClassName, None, 0, 0, 0, 0, 0,
            wt.HWND(HWND_MESSAGE), None, cls.hInstance, None,
        )
        if not hwnd:
            self._fail("couldn't create the hotkey listener window")
            return
        rid = RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, hwnd)  # generic keyboard
        if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
            self._fail("couldn't register for keyboard input — hotkey won't work")
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

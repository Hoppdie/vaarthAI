"""One question to Windows UI Automation: is the focused element a password box?

Browsers draw their own text fields, so only the accessibility layer knows.
Called through raw COM vtables to avoid a dependency for a single property.
Nothing else about the element (name, text) is read.
"""

import ctypes
import ctypes.wintypes as wt
import uuid

ole32 = ctypes.OleDLL("ole32")
CLSCTX_INPROC_SERVER = 1
COINIT_MULTITHREADED = 0
_CLSID = "ff48dba4-60ef-4201-aa87-54103eef594e"  # CUIAutomation
_IID = "30cbe57d-d9d0-452a-ab13-7ac5ac4825ee"    # IUIAutomation

# vtable slots, from UIAutomationClient.h
_RELEASE, _GET_FOCUSED_ELEMENT, _GET_IS_PASSWORD = 2, 8, 35


def _guid(text: str):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(obj: ctypes.c_void_p, slot: int, *args) -> int:
    vtable = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *(type(a) for a in args))
    return proto(vtable[slot])(obj, *args)


def focused_is_password() -> bool:
    """False when Windows can't tell: a missed password box is no worse than
    typing by hand, while a false alarm would block every app."""
    try:
        ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        owns_com = True
    except OSError:  # this thread already runs COM in another mode; still usable
        owns_com = False
    automation, element = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole32.CoCreateInstance(_guid(_CLSID), None, CLSCTX_INPROC_SERVER, _guid(_IID),
                               ctypes.byref(automation))
        if _call(automation, _GET_FOCUSED_ELEMENT, ctypes.pointer(element)) < 0 or not element:
            return False
        answer = wt.BOOL(0)
        return _call(element, _GET_IS_PASSWORD, ctypes.pointer(answer)) >= 0 and bool(answer.value)
    except OSError:
        return False
    finally:
        for obj in (element, automation):
            if obj:
                _call(obj, _RELEASE)
        if owns_com:
            ole32.CoUninitialize()

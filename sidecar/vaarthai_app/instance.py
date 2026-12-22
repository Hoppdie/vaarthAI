"""One VaarthAI at a time. Starting it again opens the window of the running one."""

import ctypes
import ctypes.wintypes as wt
import threading

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.CreateMutexW.restype = kernel32.CreateEventW.restype = wt.HANDLE
kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
kernel32.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
kernel32.SetEvent.argtypes = [wt.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
ERROR_ALREADY_EXISTS = 183
INFINITE = 0xFFFFFFFF


def first(on_second_start) -> bool:
    """True for the first instance; on_second_start() is then called (on another
    thread) each time someone starts VaarthAI again. Otherwise tell the running
    one, and return False."""
    # use_last_error: a bare GetLastError() call can see an error code already
    # clobbered by ctypes' own Win32 calls in between
    mutex = kernel32.CreateMutexW(None, False, "VaarthAI-single-instance")
    # no handle: it exists but belongs to a VaarthAI started as administrator
    running = not mutex or ctypes.get_last_error() == ERROR_ALREADY_EXISTS
    event = kernel32.CreateEventW(None, False, False, "VaarthAI-show")
    if running:
        kernel32.SetEvent(event)
        return False

    def wait():
        while kernel32.WaitForSingleObject(event, INFINITE) == 0:
            on_second_start()

    threading.Thread(target=wait, daemon=True, name="second-start").start()
    return True

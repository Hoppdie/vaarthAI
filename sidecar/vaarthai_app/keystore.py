"""Prompt mode's API keys, in Windows Credential Manager.

Not in settings.json: Windows keeps these for this user only, encrypted, and
they don't travel with a copied settings file. Nothing here logs or shows a key.
"""

import ctypes
import ctypes.wintypes as wt

advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2   # this user, this PC; not roamed to other PCs
ERROR_NOT_FOUND = 1168
PREFIX = "VaarthAI/prompt/"
MAX_BYTES = 2560                 # Windows' limit for a generic credential


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wt.DWORD), ("Type", wt.DWORD), ("TargetName", wt.LPWSTR), ("Comment", wt.LPWSTR),
        ("LastWritten", wt.FILETIME), ("CredentialBlobSize", wt.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wt.DWORD),
        ("AttributeCount", wt.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wt.LPWSTR),
        ("UserName", wt.LPWSTR),
    ]


advapi32.CredReadW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(ctypes.POINTER(CREDENTIAL))]
advapi32.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIAL), wt.DWORD]
advapi32.CredDeleteW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD]
advapi32.CredFree.argtypes = [ctypes.c_void_p]


def get(name: str) -> str:
    """The saved key, or "" if there is none."""
    found = ctypes.POINTER(CREDENTIAL)()
    if not advapi32.CredReadW(PREFIX + name, CRED_TYPE_GENERIC, 0, ctypes.byref(found)):
        if ctypes.get_last_error() == ERROR_NOT_FOUND:
            return ""
        raise OSError(ctypes.get_last_error(), "Windows Credential Manager couldn't read the key")
    try:
        c = found.contents
        return ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize).decode("utf-8", "replace")
    finally:
        advapi32.CredFree(found)


def put(name: str, key: str) -> None:
    """Save the key; an empty one removes it."""
    key = key.strip()
    if not key:
        forget(name)
        return
    blob = key.encode("utf-8")
    if len(blob) > MAX_BYTES:
        raise ValueError("That is too long to be a key.")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    cred = CREDENTIAL(Type=CRED_TYPE_GENERIC, TargetName=PREFIX + name, CredentialBlobSize=len(blob),
                      CredentialBlob=buf, Persist=CRED_PERSIST_LOCAL_MACHINE, UserName="VaarthAI")
    if not advapi32.CredWriteW(ctypes.byref(cred), 0):
        raise OSError(ctypes.get_last_error(), "Windows Credential Manager couldn't save the key")


def forget(name: str) -> None:
    if not advapi32.CredDeleteW(PREFIX + name, CRED_TYPE_GENERIC, 0) and ctypes.get_last_error() != ERROR_NOT_FOUND:
        raise OSError(ctypes.get_last_error(), "Windows Credential Manager couldn't remove the key")

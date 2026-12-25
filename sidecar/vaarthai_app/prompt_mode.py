"""Prompt mode, app side: when a dictation becomes a prompt, and which writer writes it.

On when the user switches it on, and by itself in coding apps once a writer is
set up (so a new user dictating in VS Code doesn't hit a 3 GB download or a
missing key). The decision is made for the window the user was in when they
finished speaking, the same window the text goes to.
"""

import ctypes
import ctypes.wintypes as wt
import os
import threading

from . import keystore

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
kernel32.CloseHandle.argtypes = [wt.HANDLE]
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def window_identity(hwnd: int) -> tuple[str, str]:
    """(program file name in lower case, window title). ("", "") if Windows won't say."""
    if not hwnd:
        return "", ""
    title = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, title, 256)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    exe = ""
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if handle:
        try:
            buf, size = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                exe = os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(handle)
    return exe, title.value


def parse_apps(text: str) -> list[str]:
    return [a.strip() for a in text.replace(";", ",").replace("\n", ",").split(",") if a.strip()]


def matches(apps: list[str], exe: str, title: str) -> bool:
    """Entries ending in .exe match the program; anything else, a word in the title."""
    low = title.lower()
    for app in apps:
        a = app.lower()
        if a.endswith(".exe"):
            if a == exe:
                return True
        elif a in low:
            return True
    return False


class PromptMode:
    """Owned by the controller. write() runs on its worker thread; the rest on the UI thread."""

    def __init__(self, cfg):
        self.cfg = cfg
        self._writer = None
        self._made_for = None
        self._lock = threading.Lock()

    # ---------- is it set up? ----------

    def problem(self) -> str:
        """Why prompt mode can't work yet, or "" if it can. Reads only the disk and the key store."""
        w = self.cfg.prompt_writer
        if w == "local":
            from vaarthai_sidecar.promptgen import local_ready

            return "" if local_ready() else "Download the built-in prompt writer in Settings, Prompt mode."
        if w == "claude":
            if self._key("claude") or os.environ.get("ANTHROPIC_API_KEY"):
                return ""
            return "Add a Claude API key in Settings, Prompt mode."
        if not (self.cfg.prompt_other_url and self.cfg.prompt_other_model):
            return "Add the service's address and model in Settings, Prompt mode."
        return ""

    def _key(self, name: str) -> str:
        try:
            return keystore.get(name)
        except OSError:
            return ""

    # ---------- when ----------

    def wanted(self, hwnd: int) -> bool:
        """Should a dictation that ends in this window become a prompt?"""
        if self.cfg.prompt_always:
            return True
        if not self.cfg.prompt_in_apps:
            return False
        exe, title = window_identity(hwnd)
        return matches(parse_apps(self.cfg.prompt_apps), exe, title) and not self.problem()

    # ---------- the writer ----------

    def reset(self) -> None:
        """Settings or a key changed: the next prompt makes a new writer."""
        with self._lock:
            self._writer, self._made_for = None, None

    def _make(self):
        from vaarthai_sidecar import promptgen

        cfg = self.cfg
        wanted = (cfg.prompt_writer, cfg.prompt_other_url, cfg.prompt_other_model)
        if self._writer is not None and self._made_for == wanted:
            return self._writer
        if cfg.prompt_writer == "claude":
            writer = promptgen.ClaudeWriter(self._key("claude"))
        elif cfg.prompt_writer == "other":
            writer = promptgen.OtherWriter(cfg.prompt_other_url, cfg.prompt_other_model, self._key("other"))
        else:
            # the same LocalWriter for every local prompt: loading it takes seconds
            writer = self._writer if isinstance(self._writer, promptgen.LocalWriter) else promptgen.LocalWriter()
        self._writer, self._made_for = writer, wanted
        return writer

    def make(self, text: str, note_error) -> tuple[str, str, str]:
        """(what was said, the text to type, why it isn't a prompt). Only the text
        goes to the writer. If it fails, the words are typed as said."""
        from vaarthai_sidecar.promptgen import WriterError

        try:
            return text, self.write(text), ""
        except WriterError as e:
            return "", text, str(e)
        except Exception as e:  # a writer must never cost the user their words
            note_error(e)
            return "", text, f"the prompt writer failed ({type(e).__name__})"

    def preload(self) -> None:
        """Load the built-in writer into memory while someone speaks a prompt.
        Any failure waits for write(), which reports it."""
        if self.cfg.prompt_writer != "local":
            return
        try:
            with self._lock:
                if self.problem():
                    return
                writer = self._make()
            writer.preload()
        except Exception:
            pass

    def write(self, text: str) -> str:
        """The prompt, or promptgen.WriterError."""
        from vaarthai_sidecar import promptgen

        with self._lock:
            problem = self.problem()
            if problem:
                raise promptgen.WriterError(problem)
            writer = self._make()
        return promptgen.write(writer, text)

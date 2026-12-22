"""Gathers the few facts a problem report may contain (see diagnostics.py for what may not)."""

import platform
import sys
import winreg
from importlib import metadata

from .. import __version__
from ..diagnostics import Facts

_DISPLAY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_POLICY = r"SYSTEM\CurrentControlSet\Control\CI\Policy"


def _read(path: str, name: str):
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def _graphics() -> tuple[str, int]:
    """Name and memory from the registry: works when torch is blocked, and leaves the GPU alone."""
    cards = []
    for i in range(16):
        name = _read(f"{_DISPLAY}\\{i:04}", "DriverDesc")
        if name:
            memory = _read(f"{_DISPLAY}\\{i:04}", "HardwareInformation.qwMemorySize")
            cards.append((str(name), memory if isinstance(memory, int) else 0))
    return max(cards, key=lambda c: ("NVIDIA" in c[0], c[1]), default=("", 0))


def _version(package: str) -> str:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return ""


def gather(engine_state: str, device: str, model: str, last_error) -> Facts:
    gpu, memory = _graphics()
    return Facts(app_version=__version__, windows_build=sys.getwindowsversion().build, python=platform.python_version(),
                 gpu=gpu, vram_bytes=memory, engine_state=engine_state, device=device, model=model,
                 torch=_version("torch"), transformers=_version("transformers"),
                 app_control=_read(_POLICY, "VerifiedAndReputablePolicyState"), last_error=last_error)

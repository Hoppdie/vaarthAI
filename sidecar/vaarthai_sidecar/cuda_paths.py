"""Make pip-installed NVIDIA runtime DLLs visible to ctranslate2 on Windows.

ctranslate2 loads cublas/cudnn DLLs from the system PATH. The nvidia-* pip
wheels drop them inside site-packages, so we register those dirs before the
model library is imported. Must be imported before faster_whisper.
"""

import os
import sys
import types
from pathlib import Path


def stub_av_if_blocked() -> bool:
    """Windows Smart App Control blocks PyAV's unsigned FFmpeg DLLs.

    faster-whisper only needs PyAV inside decode_audio() for file decoding;
    we always pass raw numpy arrays, so a stub module keeps imports working.
    Returns True if the stub was installed.
    """
    try:
        import av  # noqa: F401

        return False
    except ImportError:
        def _blocked(*_args, **_kwargs):
            raise RuntimeError(
                "PyAV is blocked by Windows Smart App Control; "
                "file decoding is unavailable. Pass raw audio arrays instead."
            )

        stub = types.ModuleType("av")
        stub.open = _blocked
        stub.AudioFifo = _blocked
        stub.AudioResampler = _blocked
        sys.modules["av"] = stub
        return True


def register_nvidia_dlls() -> list[str]:
    registered = []
    if sys.platform != "win32":
        return registered
    # Search every import root (covers venv sys.prefix AND PYTHONPATH launches).
    candidates = [Path(sys.prefix) / "Lib" / "site-packages"]
    candidates += [Path(p) for p in sys.path if p]
    for root in candidates:
        for sub in ("nvidia/cublas/bin", "nvidia/cudnn/bin"):
            dll_dir = root / sub
            if dll_dir.is_dir() and str(dll_dir) not in registered:
                os.add_dll_directory(str(dll_dir))
                os.environ["PATH"] = str(dll_dir) + os.pathsep + os.environ.get("PATH", "")
                registered.append(str(dll_dir))
    return registered

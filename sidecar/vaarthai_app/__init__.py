"""VaarthAI desktop app: pure-Python shell (PySide6) around the local Whisper engine.

Single process — no sidecar IPC. The Rust/Tauri shell was abandoned because
Windows Smart App Control blocks locally-compiled binaries; everything here
runs under the signed system Python.
"""

__version__ = "0.2.0"

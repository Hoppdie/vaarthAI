# Architecture (v2 — pure Python, single process)

One process, one job: hotkey → mic audio → Whisper → English text typed into the focused app.

> **Why not Tauri/Rust?** The original two-process design (Tauri shell + Python
> sidecar over stdio JSON) worked, but Windows **Smart App Control** blocks
> locally-compiled unsigned binaries — every `cargo build` output. SAC stays on
> (owner's decision, it's a one-way door), so the shell was rewritten in pure
> Python: everything runs under the signed system Python. The old shell lives
> in git history (`git log -- src-tauri`).

```
┌────────────────────────────────────────────────────────┐
│ python -m vaarthai_app          (PySide6 / Qt)         │
│                                                        │
│  hotkey_hook.py   WH_KEYBOARD_LL via ctypes — true     │
│                   press/release, bare modifiers OK,    │
│                   repeat filtering, capture-for-rebind │
│  controller.py    state machine (hold=PTT, double-tap  │
│                   =toggle), owns engine+recorder+store │
│  widget.py        glass pill + settings (native Qt,    │
│                   acrylic blur via ctypes DWM)         │
│  inject.py        SendInput KEYEVENTF_UNICODE typing   │
│  fullscreen.py    SHQueryUserNotificationState — only  │
│                   REAL fullscreen (games/video), never │
│                   maximized windows                    │
│  tray.py          QSystemTrayIcon: pause/settings/quit │
│                                                        │
│  imports directly (same venv):                         │
│  vaarthai_sidecar.engine     torch+transformers        │
│                              whisper-large-v3 fp16 CUDA│
│  vaarthai_sidecar.record     sounddevice 16kHz mono    │
│  vaarthai_sidecar.datastore  SQLite + WAV logging      │
└────────────────────────────────────────────────────────┘
```

Threads: Qt main (UI + state machine) · kbd-hook (Win32 message loop) ·
engine-load (once) · transcribe (per utterance) · sounddevice callback.
Hook events cross into Qt via a `Signal(bool)` — never touch Qt from the hook thread.

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Hotkey capture | Low-level keyboard hook (ctypes) | RegisterHotKey can't bind bare Right Ctrl and spams key-repeat; the LL hook is what Discord uses |
| Fullscreen detection | `SHQueryUserNotificationState` | Rect-vs-monitor checks wrongly fire for maximized windows → app felt dead ("mic not working" bug) |
| Model | whisper-large-v3 fp16 (torch+transformers), always `task=translate` | SAC blocks ctranslate2's unsigned DLL; torch DLLs pass. English out for EN/TA/Tanglish in |
| Injection | SendInput unicode events, small chunks | Works app-agnostically incl. non-ASCII; no clipboard clobber |
| UI | Native Qt painting + acrylic composition | No web stack; glass look survives without WebView |

## Legacy (still in repo, unused by the app)

`vaarthai_sidecar/server.py` — the stdio JSON protocol from the two-process era.
Kept because it's the obvious integration point if a non-Python shell ever returns.
`vaarthai_sidecar/cli.py` — Phase 1 terminal dictation, still handy for quick tests
(`sidecar\run.cmd`).

## Failure handling

- Engine load failure → error state on the widget with the exception message.
- Mic open failure → error state; hotkey press while broken is a no-op.
- Typing into elevated windows can silently fail (Windows blocks synthetic input
  across integrity levels) — known limitation, documented in README.

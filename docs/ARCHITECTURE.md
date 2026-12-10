# Architecture — pure Python, single process

One process, one job: hotkey → mic audio → Whisper → English text typed into the focused app.

> **Why not Tauri/Rust?** The first version was a Tauri shell + Python sidecar
> over stdio JSON. Windows **Smart App Control** blocks locally-compiled,
> unsigned binaries (every `cargo build` output), so the shell was rewritten in
> pure Python running under the signed Python interpreter. The old shell is in
> git history (`git log -- src-tauri`). The same constraint rules out
> faster-whisper/ctranslate2 (unsigned DLL). torch's DLLs are unsigned too: they ran
> only while SAC's cloud reputation allowed them, and a Windows update revoked that
> (Dec 2026). A Microsoft-signed ONNX Runtime backend is the candidate replacement.

```
┌──────────────────────────────────────────────────────────┐
│ python -m vaarthai_app            (PySide6 / Qt)         │
│                                                          │
│  hotkey_hook.py  Raw Input (WM_INPUT) on a message-only  │
│                  window — observes keys, can never block │
│                  or eat them; capture-for-rebind         │
│  controller.py   state machine (hold = push-to-talk,     │
│                  double-tap = latch), owns engine,       │
│                  recorder, store, glossary; Teach flow   │
│  glossary.py     built-in Tanglish slang + user          │
│                  glossary.json, applied before typing    │
│  inject.py       WM_CHAR posted to the focused control   │
│  widget.py       pill + settings panel                   │
│  glass.py        self-rendered Liquid Glass material     │
│  controls.py     badge, waveform, buttons, switch, keycap│
│  correction.py   Teach dialog                            │
│  fullscreen.py   SHQueryUserNotificationState auto-pause │
│  tray.py         tray icon: pause / settings / quit      │
│                                                          │
│  imports directly (same venv):                           │
│  vaarthai_sidecar.engine     whisper-large-v3 fp16 CUDA, │
│                              torch + transformers        │
│  vaarthai_sidecar.record     sounddevice 16 kHz mono     │
│  vaarthai_sidecar.datastore  SQLite + WAV (opt-in)       │
└──────────────────────────────────────────────────────────┘
```

Threads: Qt main (UI + state machine) · rawinput (Win32 message loop) ·
engine-load (once) · transcribe (per utterance, serialized on an engine lock) ·
sounddevice callback. Hook events cross into Qt via a `Signal` — never touch Qt
from the hook thread.

## Pipeline per utterance

1. Hotkey down → `Recorder.start()`; release (or tap in latch mode) → audio array.
2. `Engine.transcribe`: audio longer than 30 s is split into ≤30 s windows at
   the quietest 100 ms frame (Whisper silently truncates at 30 s); silent
   windows are skipped by an RMS gate.
3. Per window: encoder once → one decoder step for language detection →
   beam search (`num_beams=5`, `task=translate`) → English text; confidence =
   exp(length-normalized log-prob).
4. `Glossary.apply` rewrites known slang; the **raw** model output is what gets
   logged, so training data is never polluted by glossary rewrites.
5. `inject.type_text` posts the text; the widget shows it briefly.

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Hotkey | Raw Input, not `WH_KEYBOARD_LL` | A low-level hook sits in the system input path; when Python is busy (GIL held during model load) every keystroke on the machine stalls. Raw Input only observes |
| Typing | `WM_CHAR` via `PostMessage` to the focused control | On Smart App Control machines `SendInput` returned success but delivered nothing. Direct window messages work in Win32, Qt and Chromium fields |
| Model | whisper-large-v3 fp16, always `task=translate` | English out for English, Tamil or Tanglish in; ~3.5 GB VRAM |
| Fullscreen auto-pause | `SHQueryUserNotificationState` | Rect-vs-monitor checks wrongly fire for maximized windows |
| Glass | Self-rendered (capture-excluded window samples the desktop behind it) | The system acrylic blurs the window's whole rectangle; it can't be clipped to a rounded pill. See [UI-DESIGN.md](UI-DESIGN.md) |
| Slang | Built-in glossary + user overrides + Teach | Fixes output today; every correction is also stored as training data for the Phase 4 fine-tune |
| Recording storage | Opt-in, local `data/` | Never on silently; nothing leaves the machine |

## Legacy (still in repo, unused by the app)

`vaarthai_sidecar/server.py` — the stdio JSON protocol from the two-process era,
kept as the integration point if a non-Python shell ever returns.
`vaarthai_sidecar/cli.py` — terminal dictation loop, handy for engine tests
(`sidecar\run.cmd`, `--smoke`, `--file x.wav`).

## Failure handling

- Engine load failure → the pill shows the error and stays in the error state.
- Mic open failure → error state; hotkey presses while broken are no-ops.
- A finished transcription never overwrites the UI of a recording already in progress.
- Typing into elevated (administrator) windows fails: Windows blocks messages across
  integrity levels. Known limitation, in the README.

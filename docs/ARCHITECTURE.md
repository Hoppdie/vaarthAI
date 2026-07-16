# Architecture

Two processes, one job: hotkey → mic audio → Whisper → English text typed into the focused app.

```
┌─────────────────────────────────────────────┐
│ Tauri shell (Rust)                          │
│  • global hotkeys (hold = PTT, tap = toggle)│
│  • glass widget window (always-on-top,      │
│    transparent, frameless)                  │
│  • text injection via enigo (keystrokes)    │
│  • tray icon + settings                     │
│  • spawns & supervises sidecar              │
└──────────────┬──────────────────────────────┘
               │ JSON over stdio (line-delimited)
┌──────────────┴──────────────────────────────┐
│ Python sidecar                              │
│  • loads faster-whisper large-v3 int8 on    │
│    CUDA once at startup (~4GB VRAM)         │
│  • records mic via sounddevice (16kHz mono) │
│  • task=translate → always English out      │
│  • logs utterances to data/                 │
└─────────────────────────────────────────────┘
```

## Why two processes

faster-whisper needs Python + CUDA; the UI needs native hotkeys, transparency, and keystroke injection. Tauri gives a tiny Rust shell with a webview for the glass UI; the sidecar keeps the model resident so transcription latency is inference-only (~1–2s per utterance on an RTX 5070).

## IPC contract (v1)

Line-delimited JSON over the sidecar's stdin/stdout.

Shell → sidecar:
```json
{"cmd": "start_recording"}
{"cmd": "stop_recording"}          // triggers transcription of the buffer
{"cmd": "cancel"}
{"cmd": "ping"}
{"cmd": "shutdown"}
```

Sidecar → shell:
```json
{"event": "ready", "model": "large-v3", "device": "cuda"}
{"event": "recording"}
{"event": "level", "rms": 0.42}     // for widget waveform animation, ~10Hz
{"event": "transcribing"}
{"event": "result", "text": "...", "utterance_id": "uuid", "duration_s": 3.2, "latency_ms": 1400}
{"event": "error", "message": "..."}
```

## Flow (push-to-talk)

1. User holds hotkey → shell sends `start_recording`, widget shows recording state.
2. User releases → `stop_recording`; widget shows transcribing state.
3. Sidecar runs faster-whisper (`task=translate`, VAD filter on), returns `result`.
4. Shell injects `text` into the focused window via enigo, widget flashes done → idle.

Toggle mode is the same with tap-to-start / tap-to-stop.

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Model | large-v3 int8 (faster-whisper/CTranslate2) | Best Tamil/Tanglish accuracy that fits 8GB alongside desktop use |
| Task | always `translate` | English out for EN/TA/mixed input; kills the language-toggle UX problem |
| Text injection | simulated keystrokes (enigo) | Works in any app; clipboard-paste fallback for very long text |
| IPC | stdio JSON lines | Simplest thing that works; no ports, no deps |
| Audio | 16kHz mono WAV buffers in memory | Whisper's native input format |

## Failure handling

- Sidecar crash → shell restarts it, widget shows reconnecting state.
- No CUDA → sidecar falls back to CPU int8 with a warning event (slow but functional).
- Focused app rejects synthetic input (elevated windows) → clipboard fallback + toast.

## Later (post-v1)

Streaming partial results, correction capture from clipboard diffing, LoRA adapter hot-swap (see FINETUNING.md).

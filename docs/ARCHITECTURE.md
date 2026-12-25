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
vaarthai_app/                     (PySide6 / Qt, one process)
  hotkey_hook.py  Raw Input on a message-only window: observes keys, can never
                  block them; shortcut capture; tells dictation from Ctrl+C
  controller.py   the dictation state machine; one Utterance per recording
  library.py      session history, saved recordings, corrections
  inject.py       types into the focused control, or says why it didn't
  uia.py          asks Windows whether the focused box is a password box
  glossary.py     built-in slang + the user's words, applied before typing
  english.py      everyday words a correction must never turn into a rule
  prompt_mode.py  when a dictation becomes a prompt, and which writer makes it
  keystore.py     prompt mode's API keys, in Windows Credential Manager
  history.py      this session's dictations, in memory only
  diagnostics.py  scrubbed details for "Report a problem"
  widget.py       the pill; panel.py its settings panel, pill_shortcut.py its shortcut chip
  glass.py        the material; controls.py, indicators.py painted controls
  motion.py       one easing clock for every animation
  window/         the full window; bridge.py is its only link to the controller,
                  prompt_link.py the one for prompt mode's card
  fullscreen.py   fullscreen apps and a locked PC
  settings.py     settings.json, where recordings go
vaarthai_sidecar/
  engine.py       Whisper on torch + transformers
  promptgen.py    prompt mode's writers: built-in (Qwen2.5 1.5B), Claude, OpenAI-compatible
  record.py       microphone, 16 kHz mono
  datastore.py    SQLite + WAV, opt-in
  export.py, cli.py
```

Threads: Qt main (UI and every decision about state) · rawinput · engine-load ·
one transcribe thread per utterance, serialized by a lock that also covers
typing · the audio callback. Other threads reach Qt only through signals, and
what the pill shows is decided in `Controller._on_finished`, on the Qt thread.

## Pipeline per utterance

1. Hotkey down → `Recorder.start()`; release (or tap in latch mode) → audio array.
2. `Engine.transcribe`: audio longer than 30 s is split into ≤30 s windows at
   the quietest 100 ms frame (Whisper silently truncates at 30 s); silent
   windows and steady noise are skipped by a level check.
3. Per window: encoder once → one decoder step for language detection →
   beam search (`num_beams=5`, `task=translate`) → English text; confidence =
   exp(length-normalized log-prob). A beam that starts repeating itself is
   ended during the search; if all of them loop, the window is decoded again
   without repeats and its confidence is capped at 0.3, which lights the pen.
4. If saving was on when the user *started* speaking, the raw model output and
   the audio are stored. The glossary is applied after that, so training data is
   never polluted by it.
5. The text is typed only if the window is still the one the user was in when
   they finished, dictation isn't paused, and the focus isn't in a password box.
   Otherwise `undelivered` carries it to the UI with the reason.
   In prompt mode (decided for that same window) the text first goes to the
   writer; the prompt is typed as one paragraph, and if the writer fails, the
   words are typed as said, with the reason on the pill. The built-in writer
   lives in normal memory and visits the graphics card only while it writes,
   since it and Whisper don't both fit on an 8 GB card with room to work.

## Key decisions

| Decision | Choice | Why |
|---|---|---|
| Hotkey | Raw Input, not `WH_KEYBOARD_LL` | A low-level hook sits in the system input path; when Python is busy (GIL held during model load) every keystroke on the machine stalls. Raw Input only observes |
| Typing | `WM_CHAR` via `PostMessage` to the focused control | On Smart App Control machines `SendInput` returned success but delivered nothing. Direct window messages work in Win32, Qt and Chromium fields |
| Model | whisper-large-v3 fp16, always `task=translate` | English out for English, Tamil or Tanglish in; ~3.5 GB VRAM |
| Fullscreen auto-pause | `SHQueryUserNotificationState` | Rect-vs-monitor checks wrongly fire for maximized windows |
| Glass | Self-rendered (capture-excluded window samples the desktop behind it) | The system acrylic blurs the window's whole rectangle; it can't be clipped to a rounded pill. See [UI-DESIGN.md](UI-DESIGN.md) |
| Slang | Built-in glossary + user overrides + Teach | Fixes output today; every correction is also stored as training data for the Phase 4 fine-tune |
| Recording storage | Opt-in, `%LOCALAPPDATA%\VaarthAI\data` | Private to the Windows user, never inside a synced or shared repo folder. A clone that already has `data/vaarthai.db` keeps using it |

## Failure handling

- Engine load failure → a plain-language error stays on the pill; the full window
  offers a retry. "idle" is never announced by an engine that isn't ready.
- The microphone closes when the key-up is lost (lock screen, UAC), when the PC is
  locked, when the device stops delivering audio, and after 10 minutes.
- Mic open failure → error state; hotkey presses while broken are no-ops.
- A finished transcription never overwrites the UI of a recording already in progress.
- Typing into elevated (administrator) windows fails: Windows blocks messages across
  integrity levels. Known limitation, in the README.

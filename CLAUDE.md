# VaarthAI — Repo Conventions

Free, local, open-source Wispr Flow clone. English + Tamil + Tanglish speech → English text, typed system-wide on Windows. Engine: `faster-whisper large-v3` (int8) on CUDA. Stack: Tauri (Rust) shell + Python sidecar.

## Ground rules
- Do what's asked; nothing more. Read a file before editing it. Keep files under ~500 lines.
- Never commit `data/` (personal audio), model weights, or secrets.
- Prefer editing existing files over creating new ones. No docs files unless asked.

## Layout
- `src-tauri/` — Rust: global hotkeys, transparent widget window, text injection (`enigo`), tray, settings, sidecar lifecycle.
- `ui/` — frontend for the glassmorphism widget (Tauri webview).
- `sidecar/` — Python: long-lived faster-whisper process, mic capture (`sounddevice`), IPC over stdio/local socket.
- `docs/` — ARCHITECTURE, ROADMAP, FINETUNING, UI-DESIGN.
- `data/` — gitignored utterance logs for the fine-tune loop.

## Core invariants
- Whisper is always called with `task=translate` → English output regardless of input language. No language toggle in v1.
- All processing is local. Audio never leaves the machine.
- 8GB VRAM budget (RTX 5070): large-v3 must be int8; fine-tuning uses LoRA/QLoRA, not full fine-tune.

## Build & verify
- Sidecar: `python -m sidecar` (venv, CUDA torch). Shell: `npm run tauri dev`.
- After engine changes, verify with a real spoken Tanglish sentence → correct English, latency <3s.

See `docs/` for detail. Update `docs/ROADMAP.md` acceptance criteria as phases complete.

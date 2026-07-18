# VaarthAI — Repo Conventions

Free, local, open-source Wispr Flow clone. English + Tamil + Tanglish speech → English text, typed system-wide on Windows. Engine: `faster-whisper large-v3` (int8) on CUDA. Stack: pure Python (PySide6 shell + engine in one process). **No Rust/Tauri — Smart App Control blocks locally-compiled binaries on this machine; never reintroduce a compiled-at-dev-time component.**

## Ground rules
- Do what's asked; nothing more. Read a file before editing it. Keep files under ~500 lines.
- Never commit `data/` (personal audio), model weights, or secrets.
- Prefer editing existing files over creating new ones. No docs files unless asked.

## Layout
- `sidecar/vaarthai_app/` — PySide6 app: keyboard hook, glass widget, tray, injection, controller.
- `sidecar/vaarthai_sidecar/` — engine (faster-whisper), mic capture, SQLite datastore, CLI, legacy stdio server.
- `sidecar/.venv/` — venv on system Python `C:\Python314` (NOT uv-managed; uv pythons fail on this machine).
- `docs/` — ARCHITECTURE, ROADMAP, FINETUNING, UI-DESIGN.
- `data/` — gitignored utterance logs for the fine-tune loop.
- Launch app: `VaarthAI.cmd` (repo root). CLI test loop: `sidecar\run.cmd`.

## Core invariants
- Whisper is always called with `task=translate` → English output regardless of input language. No language toggle in v1.
- All processing is local. Audio never leaves the machine.
- 8GB VRAM budget (RTX 5070): large-v3 must be int8; fine-tuning uses LoRA/QLoRA, not full fine-tune.

## Build & verify
- Sidecar: `python -m sidecar` (venv, CUDA torch). Shell: `npm run tauri dev`.
- After engine changes, verify with a real spoken Tanglish sentence → correct English, latency <3s.

See `docs/` for detail. Update `docs/ROADMAP.md` acceptance criteria as phases complete.

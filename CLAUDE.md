# VaarthAI — Repo Conventions

Free, local, open-source voice dictation for Windows. English + Tamil + Tanglish speech → English text, typed system-wide. Engine: **torch + transformers Whisper large-v3, fp16 CUDA**. Stack: pure Python (PySide6 shell + engine in one process).

**HARD CONSTRAINT — Smart App Control (SAC).** The primary dev machine runs SAC, which blocks unsigned DLLs and ALL locally-compiled binaries. Banned: Rust/C/C++ build outputs, faster-whisper/ctranslate2, numba/llvmlite. Known-good (bare-import-tested Dec 2026): transformers, safetensors, tokenizers, PySide6, sounddevice, onnxruntime (Microsoft-signed), numpy, av. **torch is now BLOCKED**: its DLLs are unsigned and only ran while SAC's cloud reputation allowed them; a Windows update revoked that (WinError 4551). Prefer signed binaries; bare-import-test any new native wheel before building on it.

## Ground rules
- Do what's asked; nothing more. Read a file before editing it. Keep files under ~500 lines.
- Never commit `data/` (personal audio), model weights, or secrets.
- Prefer editing existing files over creating new ones. No docs files unless asked.

## Layout
- `sidecar/vaarthai_app/` — PySide6 app: Raw Input hotkey, Liquid Glass widget (`glass.py`, `controls.py`, `widget.py`), Teach dialog, tray, injection, controller, slang glossary.
- `sidecar/vaarthai_sidecar/` — engine (torch/transformers), mic capture, SQLite datastore, export, CLI, legacy stdio server.
- `sidecar/tests/test_slang.py` — CPU-only glossary + Teach tests; run after glossary/controller changes.
- `sidecar/tests/test_ui_units.py` — CPU-only hotkey capture, settings and widget-state tests; run after UI/hotkey changes.
- `sidecar/tests/test_app_e2e.py` — offscreen full-app test (needs GPU + mic); run after any engine/controller change.
- `sidecar/.venv/` — venv on a system (python.org) Python, not uv-managed.
- `docs/` — ARCHITECTURE, ROADMAP, FINETUNING, UI-DESIGN.
- `data/` — gitignored utterance logs for the fine-tune loop (opt-in).
- Launch app: `VaarthAI.cmd` (repo root). CLI test loop: `sidecar\run.cmd`.

## Core invariants
- Whisper is always called with `task=translate` → English output regardless of input language. No language toggle in v1.
- All processing is local. Audio never leaves the machine. Saving recordings is opt-in.
- 8GB VRAM budget (RTX 5070 reference): large-v3 runs fp16 (~3.5GB); fine-tuning uses LoRA/QLoRA, not full fine-tune.

## Build & verify
- Install: see README. Run: `VaarthAI.cmd`, or `sidecar\.venv\Scripts\python.exe -m vaarthai_app` for a console.
- After engine changes, verify with a real spoken Tanglish sentence → correct English, latency <3s.

See `docs/` for detail. Update `docs/ROADMAP.md` acceptance criteria as phases complete.

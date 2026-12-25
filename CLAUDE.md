# VaarthAI — Repo Conventions

Free, local, open-source voice dictation for Windows. English + Tamil + Tanglish speech → English text, typed system-wide. Engine: **torch + transformers Whisper large-v3, fp16 CUDA**. Stack: pure Python (PySide6 shell + engine in one process).

**Smart App Control (SAC).** Many Windows 11 PCs run it. It blocks unsigned DLLs, including torch's, unless Microsoft's cloud happens to trust them. Don't add locally compiled binaries, faster-whisper/ctranslate2 or numba. Prefer signed binaries (onnxruntime is Microsoft-signed). A PC with SAC off proves nothing about SAC. Never tell users to switch it off.

## Ground rules
- Do what's asked; nothing more. Read a file before editing it. Keep files under ~500 lines.
- Never commit `data/` (personal audio), model weights, or secrets.
- Prefer editing existing files over creating new ones. No docs files unless asked.

## Layout
- `sidecar/vaarthai_app/`: the PySide6 app. `docs/ARCHITECTURE.md` lists every module.
- `sidecar/vaarthai_sidecar/`: engine, microphone, datastore, export, CLI.
- `sidecar/tests/`: `test_engine`, `test_setup`, `test_prompt`, `test_slang`, `test_dictation`, `test_ui_units`, `test_motion`, `test_window` need no GPU and run in CI. Run all eight after any change to the app. `test_app_e2e` needs the model and a GPU: run it after engine or controller changes.
- `Setup.cmd` + `scripts/setup.py`: what users run. `VaarthAI.cmd` starts the app.
- `sidecar/.venv/`: on a python.org Python 3.12 to 3.14, not uv-managed.
- `data/`: gitignored. New installs save opted-in recordings in `%LOCALAPPDATA%\VaarthAI\data`.

## Core invariants
- Whisper is always called with `task=translate` → English output regardless of input language. No language toggle in v1.
- Audio never leaves the machine. Text leaves it only in prompt mode, when the user picked Claude or another online writer and gave it a key; the built-in writer is local. Saving recordings is opt-in, and an utterance keeps the consent it was started under.
- Text is typed only where the user was when they finished speaking, never into password boxes, and never with control characters.
- A built-in slang entry must not match an English word, a name or an abbreviation.
- 8GB VRAM budget (RTX 5070 reference): large-v3 runs fp16 (~3.5GB); fine-tuning uses LoRA/QLoRA, not full fine-tune.

## Build & verify
- Install: see README. Run: `VaarthAI.cmd`, or `sidecar\.venv\Scripts\python.exe -m vaarthai_app` for a console.
- After engine changes, verify with a real spoken Tanglish sentence → correct English, latency <3s.

See `docs/` for detail. Update `docs/ROADMAP.md` acceptance criteria as phases complete.

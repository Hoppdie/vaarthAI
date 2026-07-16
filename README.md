# VaarthAI

> வார்த்தை · *vaarthai* — "word"

A **free, local, open-source** alternative to Wispr Flow — system-wide voice dictation for Windows.

Press a hotkey anywhere, speak in **English**, **Tamil**, or **Tanglish** (code-switched Tamil-English), and clean **English text** is typed straight into whatever app you're focused on. No subscription, no cloud, no audio leaving your machine.

## Why

Wispr Flow is excellent but paid (~$15/mo) and cloud-based. Whisper — the model underneath most good dictation — is free and MIT-licensed. VaarthAI wraps Whisper into the same effortless dictation UX, runs it entirely on your own GPU, and adds first-class support for Tamil and Tanglish speech.

## Highlights

- **100% local & offline** — runs `faster-whisper large-v3` on your GPU (CUDA). No audio ever leaves your PC.
- **Tanglish-native** — always outputs English text, whether you speak English, Tamil, or mix them.
- **System-wide** — dictate into any app via a global hotkey; text is injected as keystrokes.
- **Two trigger modes** — push-to-talk (hold) and toggle (tap).
- **Glassmorphism widget** — a floating, Apple-style translucent status pill.
- **Self-improving** — logs your utterances so you can later LoRA fine-tune the model to *your* voice and Tanglish style.

## Status

🚧 Early scaffold. See [docs/ROADMAP.md](docs/ROADMAP.md) for the phased build plan.

## Quick start

_Coming in Phase 1 — see the roadmap._

## Stack

Tauri (Rust shell) + Python sidecar (faster-whisper / CUDA). See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License

[MIT](LICENSE)

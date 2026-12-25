# Changelog

All notable changes to VaarthAI are written down here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/). The version is the one the app reports (`vaarthai_app.__version__`).

## [Unreleased]

### Added
- Contributor files: Code of Conduct, security policy, pull request template, a hardware report issue form, and this changelog.
- A "Future planning" section in the roadmap.

## [0.2.0] - 2026-12-25

First public beta. Windows only; fast enough for daily use only on NVIDIA graphics cards.

### Added
- **Dictation:** hold Right Ctrl, speak Tamil, English or Tanglish, let go, and English text is typed into the app you're in. Double-tap to talk hands-free. The shortcut can be changed.
- **Engine:** Whisper large-v3 (fp16, CUDA) on PyTorch and transformers, always with `task=translate`. Whisper medium on 4 GB cards; the processor as a slow fallback. Audio longer than 30 seconds is split; repetition loops are stopped; the app starts offline once the model is downloaded (2026-12-22).
- **Prompt mode:** a dictation becomes a clear prompt for Claude Code, Cursor, ChatGPT and similar tools. Writers: a built-in local one, Claude with your own key, or any OpenAI-compatible address. Turns on by itself in listed coding apps. Keys are kept in Windows Credential Manager (2026-12-25).
- **Slang:** a built-in Tanglish glossary (about 45 entries, with spelling variants), your own words in Dictionary or `glossary.json`, and correcting a word once teaches it (2026-11-17).
- **Pill and full window:** a frosted-glass pill that never takes the focus, with history, dictionary, settings and help in a full window; one correction dialog; motion (2026-11-02 to 2026-12-22).
- **Recordings, opt-in:** with *Save recordings on this PC* on, audio and its text are kept in `%LOCALAPPDATA%\VaarthAI\data` for future fine-tuning, with flag-as-wrong, corrections and an export to a dataset manifest. Off by default.
- **Setup:** `Setup.cmd` finds or installs Python, picks the PyTorch build for the graphics card, checks downloads, tests the microphone, and repairs or resumes when run again (2026-12-22).
- **Reports:** Help, Report a problem shows the details first and links to a short form or a GitHub issue.
- CI runs eight test suites that need no GPU on Python 3.12 and 3.14. A project website in `site/`.

### Changed
- The app shell moved from Tauri to pure Python and PySide6, and the engine from faster-whisper to PyTorch and transformers, because Smart App Control blocked the earlier components (2026-07-19, 2026-07-26).
- Typing uses window messages to the focused control, which works on PCs where `SendInput` delivered nothing (2026-07-29).

### Fixed
- Text going to the wrong window, a stuck microphone, consent gaps in recording, and slang replacements corrupting normal words (2026-12-22).
- The correction button, and findings from two rounds of release testing (2026-12-22).

### Security and privacy
- Audio never leaves the PC. Text leaves only in prompt mode, to the online writer the user chose.
- Nothing is typed into a password box Windows can recognise, or into a window the user has left.

### Known limits
- Smart App Control on some Windows 11 PCs blocks PyTorch, so VaarthAI can't run there yet.
- Apps running as administrator, and some games, don't accept the typed text.
- Output is always English.

[Unreleased]: https://github.com/Hoppdie/vaarthAI/compare/main...HEAD
[0.2.0]: https://github.com/Hoppdie/vaarthAI/commits/main

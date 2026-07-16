# Roadmap

Build-first, tune-later. The app is also the data-collection instrument for the eventual Tanglish fine-tune.

## Phase 1 — Engine proof (sidecar only)

CLI-only: run the sidecar, hold Enter (or a key) to record, release, get English text printed.

- [ ] Python venv with faster-whisper + CUDA torch working on the RTX 5070
- [ ] large-v3 int8 loads in ≤4.5GB VRAM
- [ ] Mic capture at 16kHz mono via sounddevice
- [ ] `task=translate` pipeline with VAD filter

**Accept when:** a spoken Tanglish sentence (e.g. "naan office ku poren, meeting reschedule pannu") comes back as correct English text in under 3 seconds after key release.

## Phase 2 — The app (daily driver)

Tauri shell wrapping the sidecar.

- [ ] Sidecar spawn/supervise + stdio JSON IPC (contract in ARCHITECTURE.md)
- [ ] Global hotkeys: hold = push-to-talk, tap = toggle
- [ ] Glassmorphism floating widget (spec in UI-DESIGN.md) with idle / recording / transcribing / done states
- [ ] Text injection into focused app via enigo; clipboard fallback
- [ ] Tray icon: pause, settings, quit
- [ ] Windows installer via `tauri build`

**Accept when:** you can dictate a WhatsApp Web message and a VS Code comment hands-free, and you use it voluntarily for a full day.

## Phase 3 — Data collection

Every utterance becomes potential training data.

- [ ] Log per utterance: `data/YYYY-MM-DD/{uuid}.wav` + `{uuid}.json` (model output, timings, model version)
- [ ] "Flag as wrong" affordance on the widget (stores flag + optional corrected text)
- [ ] Export script → HuggingFace-datasets-ready manifest (audio path, reference text)
- [ ] Privacy: data/ is gitignored and stays local; a settings switch disables logging

**Accept when:** after a week of normal use, the export script produces a clean dataset manifest with flagged/corrected pairs.

## Phase 4 — Personal Tanglish fine-tune

- [ ] Baseline eval: WER/BLEU of stock large-v3 on a held-out slice of collected data
- [ ] LoRA fine-tune of whisper-medium (safe on 8GB) — first experiment
- [ ] QLoRA on large-v3 — second experiment, if medium shows gains
- [ ] Adapter loading in the sidecar behind a settings flag (A/B against stock)
- [ ] Re-run eval; keep the adapter only if it beats baseline on held-out data

**Accept when:** fine-tuned model measurably beats stock on YOUR held-out Tanglish set, and daily use feels better, not just benchmarks.

**Trigger:** don't start Phase 4 before ~5–10 hours of collected audio; generic Common Voice Tamil is a fallback mix-in, not the base.

## Out of scope (v1)

macOS/Linux, real-time streaming transcription, auto language detection, app-store distribution, cloud anything.

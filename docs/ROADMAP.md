# Roadmap

Build-first, tune-later. The app is also the data-collection instrument for the eventual Tanglish fine-tune.

## Phase 1 — Engine proof (sidecar only) ✅ DONE (2026-07-17)

CLI-only: run the sidecar, hold Enter (or a key) to record, release, get English text printed.

- [x] Python venv (system Python 3.14) with faster-whisper on CUDA, RTX 5070
- [x] large-v3 int8 loads on CUDA (~17s startup incl. warmup)
- [x] Mic capture at 16kHz mono via sounddevice
- [x] `task=translate` pipeline with VAD filter

**Accepted:** live test — English verbatim; pure Tamil → clean English; Tanglish → fluent English with minor meaning drift (pronoun swap, one verb paraphrase). Latency 735–995ms per utterance, 3x under target. Baseline is strong ⇒ cascade experiment stays shelved; correction logging (Phase 3) is the improvement path.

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

- [ ] SQLite DB (`data/vaarthai.db`) as the metadata store; WAVs stay on disk as `data/audio/{uuid}.wav`
- [ ] Per-utterance row: id, timestamp, audio path, raw transcript, corrected transcript, edited?, flagged?, confidence (avg_logprob), language + full language-probability distribution, latency_ms, duration_s, model version
- [ ] "Flag as wrong" affordance on the widget (stores flag + optional corrected text)
- [ ] Low-confidence loop: below a confidence threshold (~0.60 equiv.), widget nudges user to review/correct — corrected pairs are the highest-value training data
- [ ] Export script → HuggingFace-datasets-ready manifest (audio path, reference text) queried from SQLite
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

## v2 experiment — cascade pipeline (contingent on baseline results)

If the Phase 1/2 baseline shows `task=translate` is genuinely weak on real Tanglish (measured on logged data, not vibes), evaluate a staged pipeline behind a settings flag:

```
Whisper (transcribe) → Tanglish normalizer → local translation model (IndicTrans2/NLLB-distilled) → English
```

Ground rules for the experiment:
- **Local only.** No cloud LLM polish step — that breaks the free/offline premise.
- **VRAM must fit:** large-v3 int8 + translation model within 8GB, or drop to whisper-medium for cascade mode.
- **A/B against baseline** on the same held-out utterances (BLEU/chrF + blind preference); ship only if it wins.
- Known risk: IndicTrans2 expects clean Tamil script; the normalizer step (romanized/code-mixed → clean input) is the hard, unsolved part. The LoRA fine-tune (Phase 4) attacks the same problem with one model and is preferred if gains are comparable.

## Later ideas (post-v2, only if daily use demands them)

Voice commands ("new paragraph", "undo"), clipboard translation hotkey, live subtitle mode, domain vocabularies, real-time streaming with partial results.

## Out of scope (v1)

macOS/Linux, real-time streaming transcription, auto language detection, app-store distribution, speaker diarization, assistant-style context actions ("send message to X"), cloud anything.

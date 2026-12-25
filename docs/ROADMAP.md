# Roadmap

Build-first, tune-later. The app is also the data-collection instrument for the eventual Tanglish fine-tune.

## Phase 1 — Engine proof (sidecar only) ✅ DONE (2026-07-17)

CLI-only: run the sidecar, hold Enter (or a key) to record, release, get English text printed.

- [x] Python venv (system Python 3.14) with faster-whisper on CUDA, RTX 5070
- [x] large-v3 int8 loads on CUDA (~17s startup incl. warmup)
- [x] Mic capture at 16kHz mono via sounddevice
- [x] `task=translate` pipeline with VAD filter

**Accepted:** live test — English verbatim; pure Tamil → clean English; Tanglish → fluent English with minor meaning drift (pronoun swap, one verb paraphrase). Latency 735–995ms per utterance, 3x under target. Baseline is strong ⇒ cascade experiment stays shelved; correction logging (Phase 3) is the improvement path.

## Phase 2 — The app (daily driver) ✅ BUILT

Rebuilt as a pure-Python PySide6 app after Smart App Control blocked the Tauri shell (see ARCHITECTURE.md). Live-tested: hotkey, typing into real apps, tray, quit.

- [x] Global hotkey via Raw Input: Right Ctrl default — hold = push-to-talk, double-tap = latch, lone tap cancels; rebind in settings
- [x] Liquid Glass pill with loading / idle / recording / transcribing / done / error states + waveform
- [x] Text injection into the focused app (WM_CHAR)
- [x] Tray icon: pause, settings, quit; fullscreen auto-pause
- [x] Engine: whisper-large-v3 fp16 on torch + transformers (faster-whisper blocked by SAC); >30 s audio chunked
- [ ] Full day of voluntary daily use
- [ ] Windows installer that passes Smart App Control

**Accept when:** you can dictate a WhatsApp Web message and a VS Code comment hands-free, and you use it voluntarily for a full day.

## Phase 3 — Data collection ✅ BUILT

Every utterance can become training data — **opt-in** (settings: *Save recordings on this PC*).

- [x] SQLite DB (`data/vaarthai.db`) as the metadata store; WAVs on disk as `data/audio/{uuid}.wav`
- [x] Per-utterance row: id, timestamp, audio path, raw transcript, corrected transcript, edited?, flagged?, confidence, language + top-5 language probabilities, latency_ms, duration_s, model version
- [x] "Flag as wrong" on the widget
- [x] Teach dialog: corrections stored as `corrected_transcript` (weighted 2× in export) and short slang fixes learned into the glossary
- [x] Export script → HuggingFace-datasets-ready manifest (`python -m vaarthai_sidecar.export`)
- [x] Privacy: data/ is gitignored and local; logging off by default with a live settings switch
- [x] Low-confidence nudge: recordings the engine had to rescue (confidence 0.3 or less) linger 4 s and light the Teach pen amber until fixed or superseded

**Accept when:** after a week of normal use, the export script produces a clean dataset manifest with flagged/corrected pairs.

## Slang ✅ BUILT

- [x] Built-in Tanglish glossary (~45 entries incl. spelling variants), user `glossary.json` overrides, `""` disables
- [x] Teach flow learns single-word/phrase fixes; rewordings are stored as training data only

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
- **Local by default.** A cloud step may only ever be opt-in and text-only, like prompt mode's Claude writer.
- **VRAM must fit:** large-v3 int8 + translation model within 8GB, or drop to whisper-medium for cascade mode.
- **A/B against baseline** on the same held-out utterances (BLEU/chrF + blind preference); ship only if it wins.
- Known risk: IndicTrans2 expects clean Tamil script; the normalizer step (romanized/code-mixed → clean input) is the hard, unsolved part. The LoRA fine-tune (Phase 4) attacks the same problem with one model and is preferred if gains are comparable.

## Next, in order

1. **Measure Tanglish quality.** About 200 real sentences from at least five speakers, judged blind by a Tamil speaker, compared with other free apps that use the same model. Nothing below should ship as a default without it.
2. **AMD, Intel and Smart App Control PCs.** An engine on signed components (ONNX Runtime), and a Microsoft Store package.
3. **Show the Tamil that was heard**, next to the English, when correcting. Whisper writes Tamil down better than it translates it.
4. **Optional Tamil correction**, local: translate that transcript with a small Tamil model, and keep Whisper's version whenever numbers, names or negations differ.
5. **Prompt mode**, separate and always previewed before inserting.

## Later ideas (post-v2, only if daily use demands them)

Voice commands ("new paragraph", "undo"), clipboard translation hotkey, live subtitle mode, domain vocabularies, real-time streaming with partial results.

## Out of scope (v1)

macOS/Linux, real-time streaming transcription, auto language detection, app-store distribution, speaker diarization, assistant-style context actions ("send message to X"), cloud anything.

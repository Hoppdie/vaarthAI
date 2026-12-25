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

## Prompt mode ✅ BUILT

- [x] Dictation becomes a prompt for AI coding tools: built-in local writer, Claude, or any OpenAI-compatible address
- [x] Turns on by itself in listed coding apps once a writer is set up; the pill shows **Prompt** while you speak
- [x] Keys in Windows Credential Manager, never in a file

## Future planning

In priority order. No dates: this is a spare-time project, and each step waits for the one before it when it depends on it.

**Status:** **Planned** = decided, will be done. **Exploring** = worth doing, the approach isn't settled. **Help wanted** = the maintainer can't do it well alone; a good place to start contributing.

| # | What | Status | Why |
|---|---|---|---|
| 1 | **Measured Tamil/Tanglish accuracy benchmark** | Planned, Help wanted | About 200 real sentences from at least five speakers, from opted-in recordings and contributed text, judged blind by Tamil speakers and compared with other free apps that use the same model. Today the only evidence is one speaker's live tests. Nothing below ships as a default without beating this baseline. |
| 2 | **LoRA fine-tune** (Phase 4 above) | Planned | Attacks the real weakness, Tanglish meaning drift, with one model. Waits for 5–10 hours of opted-in audio and for the benchmark to measure it. Method in [FINETUNING.md](FINETUNING.md). |
| 3 | **AMD and Intel GPUs** via a Microsoft-signed ONNX Runtime backend | Exploring, Help wanted | Today only NVIDIA cards are fast enough. ONNX Runtime with DirectML is signed by Microsoft, so it would also be the way to run on PCs where Smart App Control blocks PyTorch's unsigned DLLs. Needs Whisper exported to ONNX and checked for the same quality. |
| 4 | **A signed installer** | Exploring | `Setup.cmd` plus a Python download is a real hurdle for non-developers. A signed package (possibly the Microsoft Store) would install in one step, but code signing costs money and the PyTorch engine stays unsigned, so it is tied to #3. |
| 5 | **Tamil-script output option** | Exploring | Whisper writes Tamil down better than it translates it. First step: show the Tamil that was heard next to the English when correcting. Later, an option to type Tamil script. This is a deliberate exception to "always English" and must stay off by default. |
| 6 | **Tamil UI translation** | Planned, Help wanted | The app's own text is English only. Needs strings marked for translation (Qt's translation tools), then Tamil speakers to translate and review them. |
| 7 | **More slang** | Help wanted, ongoing | The built-in glossary has about 45 entries. Other regions' words, spellings and meanings are welcome, as long as no entry matches an English word, a name or an abbreviation. |
| 8 | **Better built-in prompt writer** | Exploring | The local writer is small and sometimes adds details nobody said (see the README example). Try a better local model within the 8 GB budget, or better instructions, measured on a fixed set of spoken requests. |
| 9 | **macOS / Linux** | Later, maybe | The hotkey, typing, password-box check and glass pill are all Windows-specific. Only worth it once Windows is solid and someone on those systems wants to maintain it. |

Smaller ideas from before, still open: optional local Tamil correction (translate the heard Tamil with a small Tamil model, keeping Whisper's version whenever numbers, names or negations differ); voice commands ("new paragraph", "undo"); a clipboard translation hotkey; domain vocabularies.

## Out of scope for now

Real-time streaming transcription, speaker diarization, assistant-style context actions ("send message to X"), and anything that sends audio off the PC. An online step may only ever be opt-in and text-only, like prompt mode's online writers.

# Fine-tuning: the personal Tanglish loop

## Why not one-shot tune now

There is no good off-the-shelf Tanglish (code-switched Tamil-English) dictation dataset. Common Voice Tamil is formal read speech — it doesn't match conversational dictation, your accent, or your vocabulary. The highest-value data is you, using the app daily. So the loop is:

```
use app → log utterances → flag/correct mistakes → export dataset
      ↑                                                │
      └── swap adapter into sidecar ← LoRA train ← ────┘
```

## Data collection (Phase 3)

Opt-in: turn on *Save recordings on this PC* in settings. Files go to `%LOCALAPPDATA%\VaarthAI\data` (older clones: `data/`). Audio on disk, metadata in SQLite (`data/vaarthai.db`):

| Store | Contents |
|---|---|
| `data/audio/{uuid}.wav` | 16kHz mono audio as sent to the model |
| `utterances` table | id, timestamp, audio_path, raw_transcript, corrected_transcript, edited, flagged, confidence (avg_logprob), language, language_probs (JSON), latency_ms, duration_s, model_version |

Ground truth hierarchy: `corrected_transcript` (user-provided) > unflagged model output (assumed correct) > flagged-without-correction (excluded from training, kept for eval).

**Corrections are the gold:** fixes made with the pen (*Teach*) are stored as `corrected_transcript` and exported with weight 2.0. Results the engine had to rescue (confidence 0.3 or less) stay on the pill longer so they're easier to catch and correct.

Volume target before first training run: **5–10 hours** of audio (~4–8k utterances).

## Training setup (Phase 4)

Hardware budget: RTX 5070, 8GB VRAM.

| Experiment | Method | VRAM | Notes |
|---|---|---|---|
| 1 | LoRA on whisper-medium | ~6GB | HF `transformers` + `peft`, fp16, batch 1–2 + grad accum |
| 2 | QLoRA (4-bit) on large-v3 | ~7GB | only if exp 1 shows real gains |

- Task: `translate` (matches inference exactly — train on (tanglish audio → English text) pairs).
- LoRA targets: attention q/v projections, r=16–32.
- Split: hold out 10% by day (not random) to avoid near-duplicate leakage.
- If VRAM is tight, train on Colab/Kaggle free tier instead; dataset is portable.

## Evaluation

- Metric: WER against held-out references; secondary BLEU/chrF since Tamil→English is translation-ish (multiple valid outputs).
- Always compare against the stock large-v3 baseline on the same held-out set.
- Ship rule: adapter must beat baseline on held-out data AND feel better in a week of A/B daily use. Benchmarks alone don't count.

## Serving the adapter

The engine runs on transformers, so a PEFT LoRA adapter loads directly on top of the base model (`PeftModel.from_pretrained`), or can be merged into the weights for zero overhead. Plan: a settings flag pointing at the adapter dir; stock model stays the default for instant rollback and A/B. Check that `peft` imports cleanly under Smart App Control before building on it.

## Risks

- **Self-training echo:** unflagged output treated as ground truth bakes in the model's own errors. Mitigate: weight corrected pairs higher; periodically hand-review a sample.
- **Catastrophic forgetting:** over-tuning on Tanglish degrades pure-English accuracy. Mitigate: mix ~20% pure-English utterances into training; eval both slices separately.
- **Too little data:** if gains are flat at 5h, keep collecting instead of tuning harder.

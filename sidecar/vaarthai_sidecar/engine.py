"""Whisper engine v3: PyTorch + transformers (SAC-safe stack).

History: v1/v2 used faster-whisper (CTranslate2). Windows Smart App Control
began blocking ctranslate2.dll (unsigned); torch + transformers DLLs pass.
Always task="translate": English text out for English/Tamil/Tanglish input.

API is unchanged from v2 — Engine(model_size, device) / .transcribe(audio)
returning TranscriptionResult — so controller, CLI and datastore need no edits.
"""

import math
import time
import warnings
from dataclasses import dataclass

import numpy as np

SAMPLE_RATE = 16_000

# Model ids: keep accepting the old short names.
_MODEL_IDS = {
    "large-v3": "openai/whisper-large-v3",
    "large-v3-turbo": "openai/whisper-large-v3-turbo",
    "medium": "openai/whisper-medium",
    "small": "openai/whisper-small",
}

# Below this RMS the clip is treated as silence (replaces faster-whisper's VAD
# for hallucination control; recording start/stop is already user-controlled).
SILENCE_RMS = 0.0035

# Whisper's feature extractor silently truncates input to 30s, so longer clips
# (hands-free dictation) are cut into windows, split at the quietest 100ms
# frame in the last 5s of each window so words aren't chopped in half.
_WINDOW = SAMPLE_RATE * 30
_SPLIT_SEARCH = SAMPLE_RATE * 5
_FRAME = SAMPLE_RATE // 10


def _split_windows(audio: np.ndarray) -> list[np.ndarray]:
    windows, start = [], 0
    while len(audio) - start > _WINDOW:
        lo = start + _WINDOW - _SPLIT_SEARCH
        seg = audio[lo : start + _WINDOW]
        n = len(seg) // _FRAME
        energy = (seg[: n * _FRAME].reshape(n, _FRAME) ** 2).mean(axis=1)
        cut = lo + int(energy.argmin()) * _FRAME + _FRAME // 2
        windows.append(audio[start:cut])
        start = cut
    windows.append(audio[start:])
    return windows


def _rms(audio: np.ndarray) -> float:
    return float(np.sqrt(np.mean(audio**2))) if len(audio) else 0.0


@dataclass
class TranscriptionResult:
    text: str
    duration_s: float
    latency_ms: int
    language: str
    language_probability: float
    confidence: float | None  # exp(mean logprob) of generated tokens, ~0..1
    language_probs: dict | None  # top-5 {lang: prob}


class Engine:
    def __init__(self, model_size: str = "large-v3", device: str = "auto"):
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        warnings.filterwarnings("ignore", category=UserWarning)
        self.model_size = model_size
        model_id = _MODEL_IDS.get(model_size, model_size)
        t0 = time.perf_counter()

        want_cuda = device in ("auto", "cuda")
        self.device = "cuda" if (want_cuda and torch.cuda.is_available()) else "cpu"
        if device == "cuda" and self.device != "cuda":
            raise RuntimeError("CUDA requested but not available")
        self.dtype = torch.float16 if self.device == "cuda" else torch.float32

        self.processor = WhisperProcessor.from_pretrained(model_id)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            model_id, dtype=self.dtype, low_cpu_mem_usage=True
        ).to(self.device)
        self.model.eval()

        self._torch = torch
        # language-token ids for detection (e.g. "<|ta|>" -> id)
        tok = self.processor.tokenizer
        self._lang_tokens = {
            t[2:-2]: i
            for t, i in tok.get_added_vocab().items()
            if len(t) in (6, 7) and t.startswith("<|") and t.endswith("|>")
            and t[2:-2].isalpha() and len(t[2:-2]) in (2, 3)
        }
        self._lang_ids = torch.tensor(list(self._lang_tokens.values()), device=self.device)
        sot = tok.convert_tokens_to_ids("<|startoftranscript|>")
        self._sot_ids = torch.tensor([[sot]], device=self.device)

        # Warm up CUDA kernels so the first real utterance is fast. Goes through
        # _decode directly: transcribe() would short-circuit silence and never
        # touch the GPU.
        self._decode(np.zeros(SAMPLE_RATE, dtype=np.float32))
        self.load_s = time.perf_counter() - t0

    def _detect_language(self, enc) -> tuple[str, float, dict]:
        """One decoder step from SOT; softmax over language tokens."""
        torch = self._torch
        with torch.no_grad():
            logits = self.model(
                encoder_outputs=enc, decoder_input_ids=self._sot_ids
            ).logits[0, -1]
        probs = logits[self._lang_ids].softmax(dim=-1)
        names = list(self._lang_tokens.keys())
        top = probs.argsort(descending=True)[:5]
        dist = {names[i]: round(float(probs[i]), 3) for i in top}
        best = int(top[0])
        return names[best], float(probs[best]), dist

    def transcribe(self, audio: np.ndarray) -> TranscriptionResult:
        """audio: mono float32 in [-1, 1] at 16kHz, any length."""
        t0 = time.perf_counter()
        duration_s = len(audio) / SAMPLE_RATE

        texts, confs, lang = [], [], None
        for window in _split_windows(audio):
            if _rms(window) < SILENCE_RMS:
                continue
            text, conf, window_lang = self._decode(window)
            lang = lang or window_lang  # first speech window decides the language
            if text:
                texts.append(text)
            if conf is not None:
                confs.append(conf)

        if lang is None:
            return TranscriptionResult("", duration_s, 0, "silence", 1.0, None, None)
        language, lang_p, lang_probs = lang
        return TranscriptionResult(
            text=" ".join(texts),
            duration_s=duration_s,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            language=language,
            language_probability=round(lang_p, 3),
            confidence=round(sum(confs) / len(confs), 3) if confs else None,
            language_probs=lang_probs,
        )

    def _decode(self, audio: np.ndarray) -> tuple[str, float | None, tuple[str, float, dict]]:
        """Translate one <=30s window -> (text, confidence, (lang, p, top5))."""
        torch = self._torch
        feats = self.processor(
            audio, sampling_rate=SAMPLE_RATE, return_tensors="pt"
        ).input_features.to(self.device, self.dtype)

        gen_kwargs = dict(
            task="translate",
            num_beams=5,
            output_scores=True,
            return_dict_in_generate=True,
        )
        with torch.no_grad():
            enc = self.model.get_encoder()(feats, return_dict=True)
            lang = self._detect_language(enc)
            try:
                out = self.model.generate(encoder_outputs=enc, **gen_kwargs)
            except (TypeError, KeyError, ValueError):
                # some transformers versions can't generate from encoder_outputs
                out = self.model.generate(feats, **gen_kwargs)

        text = self.processor.batch_decode(
            out.sequences, skip_special_tokens=True
        )[0].strip()

        confidence = None
        scores = getattr(out, "sequences_scores", None)
        if scores is not None:
            # beam search: sequences_scores is length-normalized logprob
            confidence = round(math.exp(float(scores[0])), 3)
        return text, confidence, lang

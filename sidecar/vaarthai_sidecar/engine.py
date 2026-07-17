"""Whisper engine: loads faster-whisper once, transcribes 16kHz mono float32 audio.

Always runs task="translate": English text out for English, Tamil, or Tanglish input.
"""

import time
from dataclasses import dataclass

import numpy as np

from .cuda_paths import register_nvidia_dlls, stub_av_if_blocked

register_nvidia_dlls()
stub_av_if_blocked()

from faster_whisper import WhisperModel  # noqa: E402

SAMPLE_RATE = 16_000


@dataclass
class TranscriptionResult:
    text: str
    duration_s: float
    latency_ms: int
    language: str
    language_probability: float
    confidence: float | None  # exp(mean avg_logprob) across segments, ~0..1
    language_probs: dict | None  # top-5 {lang: prob}


class Engine:
    def __init__(self, model_size: str = "large-v3", device: str = "auto"):
        self.model_size = model_size
        t0 = time.perf_counter()
        if device in ("auto", "cuda"):
            try:
                self.model = WhisperModel(model_size, device="cuda", compute_type="int8_float16")
                self.device = "cuda"
            except Exception as e:
                if device == "cuda":
                    raise
                print(f"[engine] CUDA unavailable ({e.__class__.__name__}: {e}); falling back to CPU int8")
                self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
                self.device = "cpu"
        else:
            self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
            self.device = "cpu"
        # First inference triggers CUDA kernel autotune (~20s cold); warm up now
        # so the first real utterance is fast.
        list(self.model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), task="translate")[0])
        self.load_s = time.perf_counter() - t0

    def transcribe(self, audio: np.ndarray) -> TranscriptionResult:
        """audio: mono float32 in [-1, 1] at 16kHz."""
        t0 = time.perf_counter()
        segments, info = self.model.transcribe(
            audio,
            task="translate",
            beam_size=5,
            vad_filter=True,  # laptop mic: trim silence/fan noise around speech
            vad_parameters={"min_silence_duration_ms": 400},
            condition_on_previous_text=False,
        )
        seg_list = list(segments)
        text = " ".join(seg.text.strip() for seg in seg_list).strip()
        latency_ms = int((time.perf_counter() - t0) * 1000)
        confidence = None
        if seg_list:
            import math

            confidence = round(
                math.exp(sum(s.avg_logprob for s in seg_list) / len(seg_list)), 3
            )
        lang_probs = None
        if info.all_language_probs:
            top = sorted(info.all_language_probs, key=lambda x: -x[1])[:5]
            lang_probs = {lang: round(p, 3) for lang, p in top}
        return TranscriptionResult(
            text=text,
            duration_s=len(audio) / SAMPLE_RATE,
            latency_ms=latency_ms,
            language=info.language,
            language_probability=info.language_probability,
            confidence=confidence,
            language_probs=lang_probs,
        )

"""Whisper engine: PyTorch + transformers, always task="translate" (English out).

Public API: Engine(model_size, device), .transcribe(audio) returning
TranscriptionResult, .device, .load_s.

Three things here are deliberate, each measured on real clips:

* Loops. Whisper sometimes repeats one phrase until it runs out of tokens, and
  beam search prefers that, because a hypothesis is ranked by its average
  log-probability and every extra repeat is almost free. LoopGuard ends such
  beams with a hopeless score while the search is running, so a sane hypothesis
  wins. If none is left, _decode retries with other settings, and as a last
  resort cuts the repeats. A loop is never returned.
* Confidence. A loop scores higher than good text does, so any window that
  needed rescuing is reported at RESCUED_CONFIDENCE or less.
* Offline. The model is loaded from the local cache with no network access. The
  hub is contacted only when the model has never been downloaded.
"""

import copy
import math
import os
import re
import time
import warnings
import zlib
from dataclasses import dataclass
from pathlib import Path

# Read by huggingface_hub when it is first imported, so set before any import.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")

import numpy as np

SAMPLE_RATE = 16_000

# Model ids: keep accepting the old short names.
_MODEL_IDS = {
    "large-v3": "openai/whisper-large-v3",
    "large-v3-turbo": "openai/whisper-large-v3-turbo",
    "medium": "openai/whisper-medium",
    "small": "openai/whisper-small",
}
# Pinned so an upstream change cannot alter what users run. Models without an
# entry follow the repository's main branch.
_REVISIONS = {  # keep in step with scripts/setup.py, which downloads these
    "openai/whisper-large-v3": "06f233fe06e710322aca913c1bc4249a0d71fce1",
    "openai/whisper-medium": "abdf7c39ab9d0397620ccaea8974cc764cd0953e",
}
_WEIGHTS = "model.safetensors"
_NEEDED = (_WEIGHTS, "config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json")

_FRAME = SAMPLE_RATE // 10  # 100 ms

# A window is silent when even its loudest 300 ms is below this RMS. Averaging
# over the whole window would drop one quiet sentence inside a long pause.
SILENCE_RMS = 0.0035
# Steady noise (a fan, mains hum) has no quiet frames; speech always does. The
# loudest 300 ms was 16x or more above the quiet frames in real clips, 1.1x in noise.
_MIN_CONTRAST = 1.3

# Whisper's feature extractor silently truncates input to 30s, so longer clips
# (hands-free dictation) are cut into windows, split at the quietest 100ms
# frame in the last 5s of each window so words aren't chopped in half.
_WINDOW = SAMPLE_RATE * 30
_SPLIT_SEARCH = SAMPLE_RATE * 5
_MIN_TAIL = SAMPLE_RATE // 2  # never leave a last window shorter than this
_MIN_AUDIO = SAMPLE_RATE // 10

# Token budget per window; no clean output reached it in testing.
_BUDGET_BASE, _BUDGET_PER_S, _BUDGET_MAX = 16, 10, 440

# Whisper invents a stock phrase for any audio without speech. Above the first
# probability of "no speech" the window is dropped; above the second it is dropped
# only when the text is one of those phrases.
_NO_SPEECH, _NO_SPEECH_STOCK = 0.6, 0.2
_STOCK_PHRASES = {
    "you", "so", "okay", "thank you", "thanks for watching", "thank you for watching",
    "thank you so much for watching", "please subscribe", "bye", "silence", "",
}

_PRUNED = -1e4  # log-prob given to a looping beam's forced ending
_MAX_COMPRESSION = 2.4  # OpenAI's reference threshold for "too repetitive"
_GRACE_TOKENS = 12  # what the other beams may still add once one has looped
RESCUED_CONFIDENCE = 0.3

# Decoding settings, tried in order until one gives a clean result.
_ATTEMPTS = (
    dict(num_beams=5),
    # Exact four-token repeats forbidden: never looped in testing, but it can clip
    # a repeat the speaker really said, so only as a fallback.
    dict(no_repeat_ngram_size=4),
    dict(do_sample=True, temperature=0.4, top_k=0),
)


def _split_windows(audio: np.ndarray) -> list[np.ndarray]:
    windows, start = [], 0
    while _WINDOW < len(audio) - start:
        lo = start + _WINDOW - _SPLIT_SEARCH
        seg = audio[lo : min(start + _WINDOW, len(audio) - _MIN_TAIL)]
        cut = lo + int(_frame_power(seg).argmin()) * _FRAME + _FRAME // 2
        windows.append(audio[start:cut])
        start = cut
    windows.append(audio[start:])
    return windows


def _frame_power(audio: np.ndarray) -> np.ndarray:
    n = len(audio) // _FRAME
    return (audio[: n * _FRAME].reshape(n, _FRAME) ** 2).mean(axis=1)


def _speech_level(audio: np.ndarray) -> float:
    """RMS of the loudest 300 ms (of the whole clip when it is shorter)."""
    if len(audio) == 0:
        return 0.0
    power = _frame_power(audio)
    if len(power) < 3:
        return float(np.sqrt(np.mean(audio**2)))
    return float(np.sqrt(np.convolve(power, np.ones(3) / 3, "valid").max()))


def _has_speech(audio: np.ndarray) -> bool:
    """Cheap level check, before any model work."""
    level = _speech_level(audio)
    if len(audio) < _MIN_AUDIO or level < SILENCE_RMS:
        return False
    if len(audio) < SAMPLE_RATE:
        return True  # too short to judge contrast
    quiet = float(np.sqrt(np.percentile(_frame_power(audio), 10)))
    return _MIN_CONTRAST * quiet < level


def _repeats_allowed(period: int) -> int:
    """How often a unit of this many tokens may repeat before it counts as a loop.

    People do say "no, no, no, no"; nobody dictates one sentence four times over.
    """
    if period == 1:
        return 8
    if period < 4:
        return 6
    return 4 if period < 13 else 3


def _ends_in_loop(ids: list) -> bool:
    n = len(ids)
    for period in range(1, n // 3 + 1):
        if ids[-1] != ids[-1 - period]:
            continue
        need = _repeats_allowed(period)
        if need * period <= n and ids[-need * period :] == ids[-period:] * need:
            return True
    return False


def _norm(word: str) -> str:
    return re.sub(r"\W+", "", word).lower() or word


def _loop_span(words: list, limit: int = 99) -> tuple[int, int, int] | None:
    """First looping phrase in a word list, as (start, period, repeats).

    A phrase repeated `limit` times is a loop whatever its length."""
    keys = [_norm(w) for w in words]
    n = len(keys)
    for start in range(n):
        for period in range(1, (n - start) // 3 + 1):
            unit, count = keys[start : start + period], 1
            while keys[start + count * period : start + (count + 1) * period] == unit:
                count += 1
            if min(limit, _repeats_allowed(period)) <= count:
                return start, period, count
    return None


def _is_loop(text: str) -> bool:
    raw = text.encode("utf-8")
    if not raw:
        return False
    return _MAX_COMPRESSION < len(raw) / len(zlib.compress(raw)) or _loop_span(text.split()) is not None


def _is_stock_phrase(text: str) -> bool:
    return " ".join(re.findall(r"[a-z']+", text.lower())) in _STOCK_PHRASES


def _cut_loops(text: str) -> str:
    """Last resort: keep one copy of each looping phrase; nothing if that fails."""
    words = text.split()
    while (span := _loop_span(words, limit=3)) is not None:
        start, period, count = span
        del words[start + period : start + period * count]
    text = " ".join(words)
    return "" if _is_loop(text) else text


class LoopGuard:
    """Logits processor: a beam that has started looping may only stop, at a
    score no real hypothesis can lose to. Other beams are untouched, so output
    that was already clean stays the same.

    Also a stopping criterion (out_of_time): once a beam has looped the others
    tend to follow, so they get a few more tokens to finish and no longer."""

    def __init__(self, prompt_len: int, eos_id: int):
        self.prompt_len, self.eos_id = prompt_len, eos_id
        self.tripped, self.deadline = False, math.inf

    def __call__(self, input_ids, scores):
        for i, ids in enumerate(input_ids[:, self.prompt_len :].tolist()):
            if _ends_in_loop(ids):
                if not self.tripped:
                    self.tripped = True
                    self.deadline = input_ids.shape[1] + _GRACE_TOKENS
                scores[i] = -math.inf
                scores[i, self.eos_id] = _PRUNED
        return scores

    def out_of_time(self, input_ids, scores, **_):
        late = self.deadline <= input_ids.shape[1]
        return input_ids.new_full((input_ids.shape[0],), late, dtype=bool)


@dataclass
class TranscriptionResult:
    text: str
    duration_s: float
    latency_ms: int
    language: str
    language_probability: float
    confidence: float | None  # exp(mean logprob) of generated tokens, ~0..1
    language_probs: dict | None  # top-5 {lang: prob}
    incomplete: bool = False  # some of the recording could not be transcribed


def _model_folder(model_id: str) -> str:
    """Local folder holding the model; downloads it only when it is not there."""
    if Path(model_id).is_dir():
        return model_id  # e.g. a fine-tuned checkpoint on disk
    from huggingface_hub import snapshot_download

    where = dict(repo_id=model_id, revision=_REVISIONS.get(model_id), token=False)
    try:
        folder = Path(snapshot_download(local_files_only=True, **where))
        if all((folder / name).is_file() for name in _NEEDED):
            return str(folder)
    except OSError:
        pass  # not cached yet
    try:
        # One file at a time: with several, huggingface_hub's threads race while it
        # finds out that Windows allows no symlinks, and the first download fails.
        return snapshot_download(allow_patterns=["*.json", "*.txt", _WEIGHTS], max_workers=1, **where)
    except Exception as e:
        raise RuntimeError(
            f"The speech model ({model_id}) is not on this PC yet and could not be "
            "downloaded. Connect to the internet once, check there are about 3 GB "
            f"free, and start again. ({type(e).__name__})"
        ) from e


class Engine:
    def __init__(self, model_size: str = "large-v3", device: str = "auto"):
        import torch
        from transformers import WhisperForConditionalGeneration, WhisperProcessor

        warnings.filterwarnings("ignore", category=UserWarning)
        self.model_size = model_size
        t0 = time.perf_counter()

        want_cuda = device in ("auto", "cuda")
        self.device = "cuda" if (want_cuda and torch.cuda.is_available()) else "cpu"
        if device == "cuda" and self.device != "cuda":
            raise RuntimeError("CUDA requested but not available")
        self.dtype = torch.float16 if self.device == "cuda" else torch.float32

        folder = _model_folder(_MODEL_IDS.get(model_size, model_size))
        self.processor = WhisperProcessor.from_pretrained(folder, local_files_only=True)
        self.model = WhisperForConditionalGeneration.from_pretrained(
            folder, dtype=self.dtype, low_cpu_mem_usage=True,
            use_safetensors=True, local_files_only=True,
        ).to(self.device)
        self.model.eval()

        self._torch = torch
        # language-token ids for detection (e.g. "ta" maps to the id of its token)
        tok = self.processor.tokenizer
        self._lang_tokens = {
            t[2:-2]: i
            for t, i in tok.get_added_vocab().items()
            if len(t) in (6, 7) and t.startswith("<|") and t[2:-2].isalpha()
        }
        self._lang_ids = torch.tensor(list(self._lang_tokens.values()), device=self.device)
        special = tok.convert_tokens_to_ids
        self._no_speech = special("<|notimestamps|>") - 1
        self._sot = special("<|startoftranscript|>")
        self._task = [special("<|translate|>"), special("<|notimestamps|>")]
        self._eos = self.model.generation_config.eos_token_id
        self._sot_ids = torch.tensor([[self._sot]], device=self.device)
        self._gen_config = copy.deepcopy(self.model.generation_config)
        self._gen_config.forced_decoder_ids = None  # the prompt is passed explicitly
        self._gen_config.max_length = None

        # Warm up CUDA kernels so the first real utterance is fast. Silence would
        # be dropped before the slow part, so run encoder and beam search directly.
        self._generate(self._encode(np.zeros(SAMPLE_RATE, np.float32)), "en", 8, _ATTEMPTS[0])
        self.load_s = time.perf_counter() - t0

    def _encode(self, audio: np.ndarray):
        feats = self.processor(
            audio, sampling_rate=SAMPLE_RATE, return_tensors="pt"
        ).input_features.to(self.device, self.dtype)
        with self._torch.no_grad():
            return self.model.get_encoder()(feats, return_dict=True)

    def _detect_language(self, enc) -> tuple[tuple[str, float, dict], float]:
        """One decoder step from SOT: (language, p, top5) and P(no speech)."""
        torch = self._torch
        with torch.no_grad():
            logits = self.model(
                encoder_outputs=enc, decoder_input_ids=self._sot_ids
            ).logits[0, -1].float()
        no_speech = float(logits.softmax(dim=-1)[self._no_speech])
        probs = logits[self._lang_ids].softmax(dim=-1)
        names = list(self._lang_tokens.keys())
        top = probs.argsort(descending=True)[:5].tolist()
        dist = {names[i]: round(float(probs[i]), 3) for i in top}
        return (names[top[0]], float(probs[top[0]]), dist), no_speech

    def transcribe(self, audio: np.ndarray) -> TranscriptionResult:
        """audio: mono float32 in [-1, 1] at 16kHz, any length."""
        t0 = time.perf_counter()
        duration_s = len(audio) / SAMPLE_RATE

        texts, confs, weights, lang, failure = [], [], [], None, None
        for window in _split_windows(audio):
            if not _has_speech(window):
                continue
            try:
                text, conf, window_lang = self._decode_with_retry(window)
            except Exception as e:  # don't lose ten minutes over one window
                failure = e
                continue
            if conf is not None:
                lang = lang or window_lang  # first speech window decides the language
                if text:
                    texts.append(text)
                confs.append(conf)
                weights.append(len(window))

        if failure is not None:
            if not texts:
                raise failure
            confs.append(0.0)
            weights.append(1)
        if lang is None:
            return TranscriptionResult("", duration_s, 0, "silence", 1.0, None, None)
        language, lang_p, lang_probs = lang
        confidence = None
        if confs:
            confidence = float(np.average(confs, weights=weights))
            if min(confs) <= RESCUED_CONFIDENCE:
                confidence = min(confidence, RESCUED_CONFIDENCE)  # one bad part needs a look
            confidence = round(confidence, 3)
        return TranscriptionResult(
            text=" ".join(texts),
            duration_s=duration_s,
            latency_ms=int((time.perf_counter() - t0) * 1000),
            language=language,
            language_probability=round(lang_p, 3),
            confidence=confidence,
            language_probs=lang_probs,
            incomplete=failure is not None,
        )

    def _decode_with_retry(self, window: np.ndarray):
        """Another app can fill the graphics memory for a moment: free ours, try again."""
        try:
            return self._decode(window)
        except self._torch.cuda.OutOfMemoryError:
            pass  # outside this block, so the failed attempt's tensors are released
        self._torch.cuda.empty_cache()
        return self._decode(window)

    def _decode(self, audio: np.ndarray) -> tuple[str, float | None, tuple[str, float, dict]]:
        """Translate one window of at most 30s: (text, confidence, (lang, p, top5)).

        Confidence is None when the window held no speech."""
        enc = self._encode(audio)
        lang, no_speech = self._detect_language(enc)
        if _NO_SPEECH < no_speech:
            return "", None, lang
        budget = min(_BUDGET_MAX, int(_BUDGET_BASE + _BUDGET_PER_S * len(audio) / SAMPLE_RATE))

        best = ""
        for k, options in enumerate(_ATTEMPTS):
            text, score, finished = self._generate(enc, lang[0], budget, options)
            if finished and _PRUNED / 1000 < score and not _is_loop(text):
                stock = _NO_SPEECH_STOCK < no_speech and _is_stock_phrase(text)
                if stock or not re.search(r"\w", text):
                    return "", None, lang
                conf = math.exp(min(0.0, score))
                # four repeats may be real speech: keep them, but ask for a look
                if k or _loop_span(text.split(), limit=4) is not None:
                    conf = min(conf, RESCUED_CONFIDENCE)
                return text, round(conf, 3), lang
            best = best or _cut_loops(text)
        return best, 0.0, lang

    def _generate(self, enc, language: str, budget: int, options: dict) -> tuple[str, float, bool]:
        """One decoding attempt: (text, mean logprob, ended by itself)."""
        from transformers import GenerationMixin

        torch = self._torch
        prompt = [self._sot, self._lang_tokens[language], *self._task]
        config = copy.deepcopy(self._gen_config)
        config.update(max_new_tokens=budget, **{"num_beams": 1, "do_sample": False, **options})
        beams = 1 < config.num_beams
        config.update(return_dict_in_generate=True, output_scores=True)
        guard = LoopGuard(len(prompt), self._eos)
        with torch.no_grad():
            # The generic generate(), not Whisper's override: that one detects the
            # language again and copies the whole key/value cache to the CPU and
            # back, which doubled the time of a short utterance.
            out = GenerationMixin.generate(
                self.model,
                generation_config=config,
                logits_processor=[guard],
                stopping_criteria=[guard.out_of_time],
                encoder_outputs=copy.copy(enc),
                decoder_input_ids=torch.tensor([prompt], device=self.device),
            )
        new = out.sequences[0, len(prompt) :]
        if beams:
            # length-normalised logprob of the winning beam
            score = float(out.sequences_scores[0])
        else:
            steps = torch.stack(out.scores)[:, 0].float().log_softmax(-1)
            score = float(steps.gather(1, new[:, None]).mean())
        finished = len(new) != 0 and int(new[-1]) == self._eos
        text = self.processor.tokenizer.decode(new, skip_special_tokens=True).strip()
        if guard.tripped and (not beams or _loop_span(text.split(), limit=4)):
            finished = False  # the winner is the loop itself, or a shorter copy of it
        return text, score, finished

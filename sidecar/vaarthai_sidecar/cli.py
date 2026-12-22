"""Phase 1 CLI: press Enter to record, Enter to stop, English text prints.

Usage:
  vaarthai                 # interactive dictation loop
  vaarthai --smoke         # non-interactive engine check (loads model, runs synthetic audio)
  vaarthai --devices       # list microphones
  vaarthai --file x.wav    # transcribe an audio file instead of the mic
  vaarthai --model medium  # smaller/faster model
"""

import argparse
import sys
from pathlib import Path


def _resample(audio, rate: int, target: int):
    """Low-pass below the new Nyquist frequency, then interpolate; plain
    decimation would fold high sounds down into the speech band."""
    import numpy as np

    if rate > target:
        n = 64 * rate // target | 1
        t = np.arange(n) - n // 2
        kernel = np.sinc(t * target / rate * 0.95) * np.hamming(n)
        audio = np.convolve(audio, kernel / kernel.sum(), mode="same")
    at = np.arange(int(len(audio) * target / rate)) * rate / target
    return np.interp(at, np.arange(len(audio)), audio).astype(np.float32)


def main() -> None:
    ap = argparse.ArgumentParser(prog="vaarthai")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--mic", type=int, default=None, help="input device index (see --devices)")
    ap.add_argument("--smoke", action="store_true", help="load model + synthetic audio check, then exit")
    ap.add_argument("--devices", action="store_true", help="list input devices and exit")
    ap.add_argument("--file", default=None, help="transcribe this audio file and exit")
    args = ap.parse_args()

    if args.devices:
        from .record import list_input_devices

        print("Input devices:")
        print("\n".join(list_input_devices()))
        return

    if args.file and not Path(args.file).is_file():  # before spending a minute on the model
        sys.exit(f"error: no such file: {args.file}")

    import numpy as np

    from .engine import SAMPLE_RATE, Engine

    print(f"[vaarthai] loading {args.model} ({args.device})... first run downloads the model")
    engine = Engine(model_size=args.model, device=args.device)
    print(f"[vaarthai] model ready on {engine.device} in {engine.load_s:.1f}s")

    if args.smoke:
        audio = np.zeros(SAMPLE_RATE * 2, dtype=np.float32)  # 2s of silence
        result = engine.transcribe(audio)
        print(f"[smoke] transcribed 2s synthetic audio in {result.latency_ms}ms (text={result.text!r})")
        print(f"[smoke] OK: device={engine.device}")
        return

    if args.file:
        import wave  # stdlib only: PyAV/soundfile DLLs are blocked by Smart App Control

        try:
            wf = wave.open(args.file, "rb")
        except (wave.Error, EOFError) as e:
            sys.exit(f"error: {args.file} must be a 16-bit PCM WAV ({e})")
        with wf:
            if wf.getsampwidth() != 2:
                sys.exit(f"error: {args.file} must be 16-bit PCM WAV (got {wf.getsampwidth() * 8}-bit)")
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if wf.getnchannels() > 1:
                audio = audio.reshape(-1, wf.getnchannels()).mean(axis=1)
        if sr != SAMPLE_RATE:
            audio = _resample(audio, sr, SAMPLE_RATE)
        result = engine.transcribe(audio)
        print(f"\n>> {result.text}")
        print(f"   [{result.duration_s:.1f}s audio, {result.latency_ms}ms, detected={result.language} p={result.language_probability:.2f}]")
        return

    from .record import Recorder

    rec = Recorder(device=args.mic)
    print("\nDictation loop. Enter = start recording, Enter again = stop & transcribe, Ctrl+C = quit.\n")
    try:
        while True:
            input("  [idle] press Enter to record... ")
            rec.start()
            input("  [REC ] recording — press Enter to stop ")
            audio = rec.stop()
            if len(audio) < SAMPLE_RATE // 4:
                print("  (too short, ignored)\n")
                continue
            result = engine.transcribe(audio)
            print(f"\n>> {result.text}")
            print(f"   [{result.duration_s:.1f}s audio, {result.latency_ms}ms, detected={result.language} p={result.language_probability:.2f}]\n")
    except KeyboardInterrupt:
        print("\n[vaarthai] bye")
        sys.exit(0)


if __name__ == "__main__":
    main()

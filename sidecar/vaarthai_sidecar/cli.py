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

        with wave.open(args.file, "rb") as wf:
            if wf.getsampwidth() != 2:
                sys.exit(f"error: {args.file} must be 16-bit PCM WAV (got {wf.getsampwidth() * 8}-bit)")
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            if wf.getnchannels() > 1:
                audio = audio.reshape(-1, wf.getnchannels()).mean(axis=1)
        if sr != SAMPLE_RATE:
            idx = np.linspace(0, len(audio) - 1, int(len(audio) * SAMPLE_RATE / sr))
            audio = audio[idx.astype(int)]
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

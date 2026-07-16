"""IPC server: line-delimited JSON over stdio, driven by the Tauri shell.

Protocol (see docs/ARCHITECTURE.md):
  in:  {"cmd": "start_recording" | "stop_recording" | "cancel" | "ping" | "shutdown"}
  out: {"event": "ready" | "recording" | "level" | "transcribing" | "result" | "error" | "pong"}

stdout carries ONLY protocol JSON; all human-readable logging goes to stderr.
"""

import json
import sys
import threading
import time
import uuid


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def log(msg: str) -> None:
    print(f"[sidecar] {msg}", file=sys.stderr, flush=True)


class Server:
    LEVEL_INTERVAL_S = 0.1

    def __init__(self, model_size: str = "large-v3", device: str = "auto", mic: int | None = None):
        from .engine import Engine
        from .record import Recorder

        log(f"loading {model_size} ({device})...")
        self.engine = Engine(model_size=model_size, device=device)
        self.recorder = Recorder(device=mic)
        self.recording = False
        self._level_thread: threading.Thread | None = None
        emit({"event": "ready", "model": model_size, "device": self.engine.device})

    def _pump_levels(self) -> None:
        import numpy as np

        while self.recording:
            chunks = self.recorder._chunks
            if chunks:
                rms = float(np.sqrt(np.mean(chunks[-1] ** 2)))
                emit({"event": "level", "rms": round(min(1.0, rms * 8), 3)})
            time.sleep(self.LEVEL_INTERVAL_S)

    def start_recording(self) -> None:
        if self.recording:
            return
        self.recorder.start()
        self.recording = True
        self._level_thread = threading.Thread(target=self._pump_levels, daemon=True)
        self._level_thread.start()
        emit({"event": "recording"})

    def stop_recording(self) -> None:
        from .engine import SAMPLE_RATE

        if not self.recording:
            return
        self.recording = False
        audio = self.recorder.stop()
        if len(audio) < SAMPLE_RATE // 4:
            emit({"event": "error", "message": "utterance too short"})
            return
        emit({"event": "transcribing"})
        try:
            result = self.engine.transcribe(audio)
            emit({
                "event": "result",
                "text": result.text,
                "utterance_id": str(uuid.uuid4()),
                "duration_s": round(result.duration_s, 2),
                "latency_ms": result.latency_ms,
                "language": result.language,
                "language_probability": round(result.language_probability, 3),
            })
        except Exception as e:
            emit({"event": "error", "message": f"{e.__class__.__name__}: {e}"})

    def cancel(self) -> None:
        if self.recording:
            self.recording = False
            self.recorder.stop()

    def run(self) -> None:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                emit({"event": "error", "message": f"bad json: {line[:80]}"})
                continue
            cmd = msg.get("cmd")
            if cmd == "start_recording":
                self.start_recording()
            elif cmd == "stop_recording":
                self.stop_recording()
            elif cmd == "cancel":
                self.cancel()
            elif cmd == "ping":
                emit({"event": "pong"})
            elif cmd == "shutdown":
                break
            else:
                emit({"event": "error", "message": f"unknown cmd: {cmd}"})
        log("shutdown")


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(prog="vaarthai-server")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    ap.add_argument("--mic", type=int, default=None)
    args = ap.parse_args()
    Server(model_size=args.model, device=args.device, mic=args.mic).run()


if __name__ == "__main__":
    main()

"""Microphone capture: 16kHz mono float32, start/stop buffered recording."""

import numpy as np
import sounddevice as sd

from .engine import SAMPLE_RATE


class Recorder:
    def __init__(self, device: int | None = None):
        self._chunks: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self.device = device

    def start(self) -> None:
        # A still-open stream would keep feeding _chunks alongside the new one.
        if self._stream is not None:
            self.stop()
        self._chunks = []
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="float32",
            device=self.device,
            callback=self._on_audio,
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        self._stream = stream

    def _on_audio(self, indata, frames, time_info, status) -> None:
        self._chunks.append(indata[:, 0].copy())

    def stop(self) -> np.ndarray:
        assert self._stream is not None, "recorder not started"
        self._stream.stop()
        self._stream.close()
        self._stream = None
        if not self._chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(self._chunks)


def list_input_devices() -> list[str]:
    lines = []
    default_in = sd.default.device[0]
    for i, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0:
            marker = " (default)" if i == default_in else ""
            lines.append(f"  [{i}] {dev['name']}{marker}")
    return lines

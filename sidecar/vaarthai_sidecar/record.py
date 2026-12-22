"""Microphone capture: 16kHz mono float32, start/stop buffered recording."""

import time

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16_000  # same as engine.SAMPLE_RATE, without loading torch to read it


def _inputs() -> list[tuple[int, str]]:
    """(index, name) of each microphone. Windows lists every device once per
    audio API; keep to MME's, whose first entry is the sound mapper."""
    devices = sd.query_devices()
    api = next((a for a in sd.query_hostapis() if a["name"] == "MME"), None)
    ids = api["devices"] if api else range(len(devices))
    return [(i, devices[i]["name"]) for i in ids if devices[i]["max_input_channels"] > 0]


def rescan() -> None:
    """PortAudio lists devices once, when it starts. Only call while not recording."""
    sd._terminate()
    sd._initialize()


def microphones() -> list[str]:
    """Names to choose from; the mapper (first) is what "Windows default" means."""
    return [name for _, name in _inputs()[1:]]


def default_microphone() -> str:
    try:
        return sd.query_devices(kind="input")["name"]
    except Exception:
        return ""


class Recorder:
    """device: None = whatever Windows uses now, a name from microphones(), or an index."""

    def __init__(self, device: int | str | None = None):
        self._chunks: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._last_audio = 0.0
        self.device = device

    @property
    def active(self) -> bool:
        return self._stream is not None

    def _resolve(self) -> int | None:
        if isinstance(self.device, int):
            return self.device
        inputs = _inputs()
        if self.device:  # by name: indexes change whenever something is plugged in
            for i, name in inputs:
                if name == self.device:
                    return i
        # The mapper follows the Windows default at the moment it is opened;
        # sounddevice's own default is fixed when PortAudio starts.
        return inputs[0][0] if inputs else None

    def _open(self) -> sd.InputStream:
        stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            device=self._resolve(), callback=self._on_audio,
        )
        try:
            stream.start()
        except Exception:
            stream.close()
            raise
        return stream

    def start(self) -> None:
        # A still-open stream would keep feeding _chunks alongside the new one.
        if self._stream is not None:
            self.stop()
        self._chunks = []
        try:
            stream = self._open()
        except Exception:
            rescan()  # the microphone may have been plugged in since the app started
            self._chunks = []
            stream = self._open()
        self._last_audio = time.monotonic()
        self._stream = stream

    def _on_audio(self, indata, frames, time_info, status) -> None:
        self._chunks.append(indata[:, 0].copy())
        self._last_audio = time.monotonic()

    def silent_for(self) -> float:
        """Seconds since the microphone last delivered anything (unplugged, driver gone)."""
        return time.monotonic() - self._last_audio

    def level(self) -> float:
        """RMS of the newest audio; 0 once the microphone has stopped delivering."""
        if not self._chunks or self.silent_for() > 0.4:
            return 0.0
        return float(np.sqrt(np.mean(self._chunks[-1] ** 2)))

    def stop(self) -> np.ndarray:
        """Never raises: a device that vanished still leaves the audio heard so far."""
        stream, self._stream = self._stream, None
        if stream is not None:
            for close in (stream.stop, stream.close):
                try:
                    close()
                except Exception:
                    pass  # already gone; nothing left to release
        chunks, self._chunks = self._chunks, []
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def list_input_devices() -> list[str]:
    lines = []
    default_in = sd.default.device[0]
    for i, dev in enumerate(sd.query_devices()):
        if dev["max_input_channels"] > 0:
            marker = " (default)" if i == default_in else ""
            lines.append(f"  [{i}] {dev['name']}{marker}")
    return lines

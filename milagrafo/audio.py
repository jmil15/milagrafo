"""Microphone. Open only while recording; the sound is kept in memory and dropped after it is written out."""
import threading

import numpy as np
import sounddevice as sd

from .engine import RATE

BLOCK = 320          # 20 ms
MAX_SECONDS = 600


def _system():
    """The sound system of Windows or of the Mac."""
    return next((h for h in sd.query_hostapis() if "WASAPI" in h["name"] or h["name"] == "Core Audio"), None)


def microphones():
    h = _system()
    return [sd.query_devices(i)["name"] for i in h["devices"] if sd.query_devices(i)["max_input_channels"]] if h else []


class Recorder:
    def __init__(self):
        self.blocks, self.stream, self.lock = [], None, threading.Lock()

    def start(self, mic=""):
        try:
            self._open(mic)
        except Exception:
            # A microphone was plugged in or out since the list was read: read it again, once.
            sd._terminate()
            sd._initialize()
            self._open(mic)

    def _open(self, mic):
        h = _system()
        if not h or h["default_input_device"] < 0:
            raise RuntimeError("No microphone found")
        dev = next((i for i in h["devices"] if mic and sd.query_devices(i)["name"] == mic
                    and sd.query_devices(i)["max_input_channels"]), h["default_input_device"])
        self.blocks = []
        extra = sd.WasapiSettings(auto_convert=True) if "WASAPI" in h["name"] else None
        s = sd.InputStream(device=dev, samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                           extra_settings=extra, callback=self._block)
        try:
            s.start()
        except Exception:
            s.close()
            raise
        self.stream = s

    def _block(self, data, frames, when, status):
        if len(self.blocks) < MAX_SECONDS * RATE // BLOCK:
            self.blocks.append(data[:, 0].copy())

    def seconds(self):
        return len(self.blocks) * BLOCK / RATE

    def recent(self, n=1600):
        """The last n samples, for the sound waves."""
        tail = self.blocks[-(n // BLOCK):]
        return np.concatenate(tail) if tail else np.zeros(n, np.float32)

    def stop(self):
        with self.lock:
            s, self.stream = self.stream, None
        if s:
            try:
                s.stop()
            finally:
                s.close()
        a = np.concatenate(self.blocks) if self.blocks else np.zeros(0, np.float32)
        self.blocks = []
        return a


def rescan():
    """Pick up a changed default microphone. Only call while nothing records."""
    sd._terminate()
    sd._initialize()


def is_silent(a):
    """Nobody spoke: the loudest 100 ms is barely above nothing (-54 dBFS)."""
    n = len(a) // 1600
    return n == 0 or float(np.sqrt((a[:n * 1600].reshape(n, 1600) ** 2).mean(axis=1)).max()) < 0.002

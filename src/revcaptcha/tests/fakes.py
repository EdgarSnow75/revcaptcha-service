import io

import numpy as np
import soundfile as sf


class FakeTranscriber:
    def __init__(self, text):
        self.text = text
        self.calls = 0

    def transcribe(self, samples: np.ndarray) -> str:
        self.calls += 1
        return self.text


class FakeEmbedder:
    def __init__(self, vc):
        self.vc = np.array(vc)
        self.calls = 0

    def embed(self, samples: np.ndarray) -> np.ndarray:
        self.calls += 1
        return self.vc


class FakeClock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def wav_bytes(seconds=1.0) -> bytes:
    sr = 16000
    n = int(seconds * sr)
    t = np.arange(n) / sr
    tone = 0.5 * np.sin(2 * np.pi * 440 * t)
    buf = io.BytesIO()
    sf.write(buf, tone, sr, format="WAV")
    return buf.getvalue()

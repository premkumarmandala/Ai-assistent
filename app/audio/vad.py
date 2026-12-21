"""Voice activity detection and utterance segmentation.

Uses the Silero VAD v6 ONNX model that ships with faster-whisper (no PyTorch needed),
run in streaming mode by carrying the model's LSTM state between calls.
"""
from collections import deque

import numpy as np
from faster_whisper.vad import get_vad_model

WINDOW, CONTEXT = 512, 64  # 32 ms windows at 16 kHz with 64 samples of left context, as the model expects
WINDOW_MS = 32


class StreamingVad:
    """Speech probability per 32 ms window, for audio arriving in chunks of any size."""

    def __init__(self):
        self._session = get_vad_model().session
        self.reset()

    def reset(self):
        self._h = np.zeros((1, 1, 128), np.float32)
        self._c = np.zeros((1, 1, 128), np.float32)
        self._context = np.zeros(CONTEXT, np.float32)
        self._pending = np.zeros(0, np.float32)

    def process(self, audio: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Returns (windows [n, 512], speech probabilities [n]) for every complete window so far."""
        self._pending = np.concatenate([self._pending, audio.astype(np.float32, copy=False)])
        n = len(self._pending) // WINDOW
        if n == 0:
            return np.zeros((0, WINDOW), np.float32), np.zeros(0, np.float32)
        windows = self._pending[:n * WINDOW].reshape(n, WINDOW)
        self._pending = self._pending[n * WINDOW:]
        contexts = np.vstack([self._context[None, :], windows[:-1, -CONTEXT:]])
        self._context = windows[-1, -CONTEXT:].copy()
        out, self._h, self._c = self._session.run(
            None, {"input": np.concatenate([contexts, windows], axis=1), "h": self._h, "c": self._c})
        return windows, out.reshape(-1)


class Segmenter:
    """Groups VAD windows into utterances.

    feed() returns events: ("partial", audio) every `partial_ms` while someone is speaking,
    and ("final", audio) once they pause for `end_silence_ms` (or the utterance hits `max_ms`).
    """

    START, KEEP = 0.5, 0.35  # hysteresis: speech starts above START, continues while above KEEP

    def __init__(self, end_silence_ms=700, max_ms=20000, min_speech_ms=250, pre_roll_ms=300, partial_ms=1500):
        self._end, self._max = end_silence_ms // WINDOW_MS, max_ms // WINDOW_MS
        self._min_speech, self._partial = min_speech_ms // WINDOW_MS, partial_ms // WINDOW_MS
        self._pre = deque(maxlen=pre_roll_ms // WINDOW_MS)
        self._buf = None  # None while not in an utterance

    def feed(self, windows, probs) -> list[tuple[str, np.ndarray]]:
        events = []
        for window, prob in zip(windows, probs):
            if self._buf is None:
                self._pre.append(window)
                if prob >= self.START:
                    self._buf, self._silence, self._speech, self._since_partial = list(self._pre), 0, 0, 0
                    self._pre.clear()
                continue
            self._buf.append(window)
            self._silence = 0 if prob >= self.KEEP else self._silence + 1
            self._speech += prob >= self.KEEP
            self._since_partial += 1
            if self._silence >= self._end or len(self._buf) >= self._max:
                events += self._finish()
            elif self._since_partial >= self._partial:
                self._since_partial = 0
                events.append(("partial", np.concatenate(self._buf)))
        return events

    def flush(self) -> list[tuple[str, np.ndarray]]:
        """End any utterance in progress (on pause/stop)."""
        return self._finish() if self._buf is not None else []

    def _finish(self):
        buf, speech = self._buf, self._speech
        keep = len(buf) - max(0, self._silence - 6)  # drop trailing silence beyond ~200 ms
        self._buf = None
        return [("final", np.concatenate(buf[:keep]))] if speech >= self._min_speech else []

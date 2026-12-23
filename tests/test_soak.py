"""Long-meeting soak test: speech in real time through the whole in-meeting path (VAD -> Whisper -> overlay,
assistant memory, meeting history) while watching memory. Opt-in, it takes as long as you ask:

    $env:SOAK_MINUTES="10"; .venv\\Scripts\\python.exe -m pytest tests\\test_soak.py -s
"""
import ctypes
import ctypes.wintypes as wt
import os
import threading
import time

import numpy as np
import pytest

from app.ai.assistant import Assistant
from app.audio.capture import LOOPBACK, MIC, NO_DEVICE
from app.audio.pipeline import LiveTranscriber
from app.history.recorder import MeetingRecorder
from app.history.store import MeetingStore
from app.settings import Settings
from app.ui.overlay import Overlay
from tests.test_transcriber import MODELS_DIR

MINUTES = float(os.environ.get("SOAK_MINUTES", "0"))
pytestmark = pytest.mark.skipif(not MINUTES, reason="set SOAK_MINUTES to run the soak test")


class _Counters(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def memory_mb() -> float:
    """Private bytes of this process (what a leak grows)."""
    counters = _Counters(cb=ctypes.sizeof(_Counters))
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wt.HANDLE
    kernel32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(_Counters), wt.DWORD]
    assert kernel32.K32GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return counters.PagefileUsage / 2 ** 20


class LoopingSource:
    """A capture device that plays the clip, 3 s of silence, and again, in real time."""

    def __init__(self, kind, device_name, on_audio, clip):
        self.kind, self.on_audio, self.name = kind, on_audio, "Looping fake device"
        self.audio = np.concatenate([clip, np.zeros(16000 * 3)]).astype(np.float32)
        self._stop = None

    def open(self):
        self._stop = threading.Event()
        threading.Thread(target=self._play, daemon=True).start()

    def _play(self):
        next_chunk, i = time.monotonic(), 0
        while not self._stop.is_set():
            self.on_audio(self.kind, self.audio[i:i + 1600])
            i = (i + 1600) % len(self.audio)
            next_chunk += 0.1
            self._stop.wait(max(0.0, next_chunk - time.monotonic()))

    def is_active(self):
        return self._stop is not None and not self._stop.is_set()

    def close(self):
        if self._stop is not None:
            self._stop.set()


def test_long_meeting_memory_stays_flat(app, speech, tmp_path):
    settings = Settings(tmp_path / "s.ini")
    settings.set("ai/provider", "pytest-unconfigured")  # no AI requests: old transcript is dropped, not summarised
    settings.set("ai/auto_answer", False)
    live = LiveTranscriber(MODELS_DIR, lambda kind, name, cb: LoopingSource(kind, name, cb, speech))
    overlay, assistant = Overlay(settings), Assistant(settings)
    recorder = MeetingRecorder(MeetingStore(tmp_path / "meetings.db"), settings)
    finals, statuses = [], []
    for slot in (overlay.show_transcript, assistant.on_transcript, recorder.on_transcript):
        live.transcript.connect(slot)
    live.transcript.connect(lambda who, text, final: final and text and finals.append(text))
    live.status.connect(lambda state, message: statuses.append(message))
    live.start({MIC: "fake", LOOPBACK: "fake"}, "en", "auto")  # both sources: twice the load of one

    samples, start = [], time.monotonic()
    while time.monotonic() - start < MINUTES * 60:
        app.processEvents()
        time.sleep(0.05)
        minute = (time.monotonic() - start) / 60
        if not samples or minute - samples[-1][0] >= 0.5:
            samples.append((minute, memory_mb(), len(finals)))
            print(f"{minute:5.1f} min  {samples[-1][1]:7.1f} MB private  {len(finals)} lines", flush=True)
    live.stop(wait=15)
    app.processEvents()

    assert not any("falling behind" in message for message in statuses), "transcription fell behind real time"
    utterances = MINUTES * 60 / (len(speech) / 16000 + 3) * 2  # clip + pause, on two sources
    assert len(finals) >= utterances * 0.8, f"only {len(finals)} lines for ~{utterances:.0f} utterances"
    warm = [mb for minute, mb, _ in samples if minute >= min(2.0, MINUTES / 3)]
    third = max(1, len(warm) // 3)
    # each transcription briefly allocates ~200 MB, so compare the floors: a leak raises the floor
    early, late = min(warm[:third]), min(warm[-third:])
    growth = late - early
    print(f"memory floor after warm-up: {early:.0f} MB -> {late:.0f} MB ({growth:+.0f} MB), "
          f"{len(finals)} lines, overlay {overlay.transcript.blockCount()} lines, "
          f"assistant memory {assistant.memory.words} words")
    assert growth < 30, f"memory grew {growth:.0f} MB during the meeting"
    assert overlay.transcript.blockCount() <= 1000
    assert len(recorder.store.get(recorder.meeting_id)["lines"]) == len(finals)  # every line saved

"""LiveTranscriber with fake capture devices (real VAD + real Whisper model)."""
import threading
import time

import numpy as np

from app.audio.capture import LOOPBACK, MIC, NO_DEVICE
from app.audio.pipeline import DEVICE_ERROR, ERROR, IDLE, LISTENING, PAUSED, LiveTranscriber
from tests.test_transcriber import KEYWORDS, MODELS_DIR

MEETING_ONLY = {MIC: NO_DEVICE, LOOPBACK: "fake"}


class FakeSource:
    """Delivers a clip in 100 ms chunks at 2x real time, then silence, like a capture device would."""

    def __init__(self, kind, device_name, on_audio, clip, log):
        self.kind, self.on_audio, self.clip, self.log = kind, on_audio, clip, log
        self.name, self._stop = "Fake device", None

    def open(self):
        self.log.append("open")
        if self.log.count("open") <= self.log.count("fail-next"):
            raise OSError("fake device busy")
        self._stop = threading.Event()
        threading.Thread(target=self._play, daemon=True).start()

    def _play(self):
        audio = np.concatenate([np.zeros(8000), self.clip, np.zeros(16000 * 30)]).astype(np.float32)
        for i in range(0, len(audio), 1600):
            if self._stop.wait(0.05):
                return
            self.on_audio(self.kind, audio[i:i + 1600])

    def is_active(self):
        return self._stop is not None and not self._stop.is_set()

    def close(self):
        if self._stop is not None:
            self._stop.set()
            self.log.append("close")


def _make(speech, log):
    live = LiveTranscriber(MODELS_DIR, lambda kind, name, cb: FakeSource(kind, name, cb, speech, log))
    events = {"status": [], "final": [], "partial": []}
    live.status.connect(lambda state, msg: events["status"].append((state, msg)))
    live.transcript.connect(lambda who, text, final: events["final" if final else "partial"].append((who, text)))
    return live, events


def _wait(app, condition, timeout=90):
    deadline = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        app.processEvents()
        time.sleep(0.02)


def test_meeting_audio_is_transcribed_live(app, speech):
    live, events = _make(speech, [])
    live.start(MEETING_ONLY, "auto", "auto")
    # the TTS sentence has a natural pause, so it arrives as two utterances
    _wait(app, lambda: all(w in " ".join(text for _, text in events["final"]).lower() for w in KEYWORDS))
    print("\npartials:", events["partial"], "\nfinals:", events["final"])
    assert all(who == "Meeting" for who, _ in events["final"] + events["partial"])
    assert events["partial"], "no live preview while speech was in progress"
    live.stop(wait=15)
    _wait(app, lambda: live.state == IDLE)


def test_pause_releases_devices_and_resume_reopens(app, speech):
    log = []
    live, events = _make(speech, log)
    live.start(MEETING_ONLY, "en", "auto")
    _wait(app, lambda: live.state == LISTENING)
    live.pause()
    _wait(app, lambda: live.state == PAUSED)
    assert log[-1] == "close"
    live.resume()
    _wait(app, lambda: live.state == LISTENING)
    assert log.count("open") == 2
    live.stop(wait=15)
    _wait(app, lambda: live.state == IDLE)


def test_device_failure_is_reported_then_recovers(app, speech):
    log = ["fail-next"]
    live, events = _make(speech, log)
    live.start(MEETING_ONLY, "en", "auto")
    _wait(app, lambda: live.state == LISTENING)
    errors = [msg for state, msg in events["status"] if state == DEVICE_ERROR]
    assert errors and "fake device busy (retrying)" in errors[0]
    live.stop(wait=15)


def test_no_source_selected_is_an_error(app, speech):
    live, events = _make(speech, [])
    live.start({MIC: NO_DEVICE, LOOPBACK: NO_DEVICE}, "en", "auto")
    _wait(app, lambda: events["status"] and events["status"][-1][0] == ERROR, timeout=5)
    assert "no audio source selected" in events["status"][-1][1]
    assert not any(state == "loading" for state, _ in events["status"])  # fails before loading the model

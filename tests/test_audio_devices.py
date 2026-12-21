"""Real audio hardware. The loopback test plays speech through the speakers, so it only runs with AUDIO_E2E=1."""
import os
import threading
import time
import winsound

import pytest

from app.audio.capture import DEFAULT_DEVICE, LOOPBACK, MIC, NO_DEVICE, AudioSource, list_devices
from app.audio.pipeline import LISTENING, LiveTranscriber
from tests.conftest import SPEECH_WAV
from tests.test_pipeline import _wait
from tests.test_transcriber import KEYWORDS, MODELS_DIR

DEVICES = list_devices()


def test_devices_are_listed():
    assert DEVICES[LOOPBACK], "no speaker/headphone device to capture meeting audio from"


@pytest.mark.skipif(not DEVICES[MIC], reason="no microphone")
def test_microphone_delivers_16k_mono():
    received, done = [], threading.Event()
    source = AudioSource(MIC, DEFAULT_DEVICE, lambda kind, samples: received.append(samples))
    source.open()
    try:
        assert source.is_active() and source.name
        time.sleep(1.0)
    finally:
        source.close()
    total = sum(len(s) for s in received)
    assert 12000 <= total <= 20000, f"{total} samples in ~1 s, expected ~16000"
    assert all(s.ndim == 1 for s in received)


def test_missing_device_gives_clear_error():
    with pytest.raises(OSError, match="not found"):
        AudioSource(MIC, "No Such Microphone 123", lambda *a: None).open()


@pytest.mark.skipif(os.environ.get("AUDIO_E2E") != "1", reason="plays sound aloud; set AUDIO_E2E=1")
def test_speaker_audio_is_transcribed_through_loopback(app):
    live = LiveTranscriber(MODELS_DIR)
    finals = []
    live.transcript.connect(lambda who, text, final: final and finals.append((who, text)))
    live.start({MIC: NO_DEVICE, LOOPBACK: DEFAULT_DEVICE}, "auto", "auto")
    try:
        _wait(app, lambda: live.state == LISTENING)
        winsound.PlaySound(str(SPEECH_WAV), winsound.SND_FILENAME | winsound.SND_ASYNC)
        _wait(app, lambda: all(w in " ".join(t for _, t in finals).lower() for w in KEYWORDS), timeout=30)
        print("\nloopback finals:", finals)
        assert all(who == "Meeting" for who, _ in finals)
    finally:
        live.stop(wait=15)

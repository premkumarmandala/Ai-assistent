"""Uses the models in ./models (downloaded on first run). GPU test is skipped without CUDA."""
import time
from pathlib import Path

import ctranslate2
import numpy as np
import pytest

from app.audio.transcriber import Transcriber

MODELS_DIR = Path(__file__).parent.parent / "models"
KEYWORDS = ("meeting", "payment", "retries", "bank")


def _check(transcriber, speech):
    start = time.perf_counter()
    text, language = transcriber.transcribe(speech, "auto")
    elapsed = time.perf_counter() - start
    print(f"\n{transcriber.name} on {transcriber.device}: {elapsed:.2f}s for {len(speech) / 16000:.1f}s audio: {text}")
    assert language == "en"
    assert all(word in text.lower() for word in KEYWORDS), text
    return elapsed


@pytest.mark.skipif(ctranslate2.get_cuda_device_count() == 0, reason="no CUDA GPU")
def test_gpu_auto_model(speech):
    transcriber = Transcriber("auto", MODELS_DIR)
    assert transcriber.device == "GPU" and transcriber.name == "large-v3-turbo"
    assert _check(transcriber, speech) < len(speech) / 16000  # faster than real time


def test_cpu_model_and_silence(speech, monkeypatch):
    monkeypatch.setattr(ctranslate2, "get_cuda_device_count", lambda: 0)  # force the CPU path
    transcriber = Transcriber("auto", MODELS_DIR)
    assert transcriber.device == "CPU" and transcriber.name == "small"
    _check(transcriber, speech)
    text, _ = transcriber.transcribe(np.zeros(32000, np.float32), "en")
    assert len(text) < 20, f"hallucinated on silence: {text!r}"

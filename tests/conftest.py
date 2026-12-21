import wave
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app.audio.capture import Converter

DATA = Path(__file__).parent / "data"
SPEECH_WAV = DATA / "speech_en.wav"  # Windows TTS, 48 kHz stereo English


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication([])


def load_wav_16k(path=SPEECH_WAV) -> np.ndarray:
    """Load a 16-bit WAV through the same conversion the live capture uses."""
    with wave.open(str(path)) as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
        return Converter(w.getframerate(), w.getnchannels())(raw)


@pytest.fixture(scope="session")
def speech():
    return load_wav_16k()

import numpy as np
from faster_whisper.vad import get_vad_model

from app.audio.vad import WINDOW, Segmenter, StreamingVad

SILENCE = np.zeros(16000, np.float32)  # 1 s


def _padded(speech):
    audio = np.concatenate([SILENCE, speech, SILENCE, SILENCE])
    return audio[: len(audio) // WINDOW * WINDOW]


def test_streaming_matches_one_shot(speech):
    audio = _padded(speech)
    one_shot = get_vad_model()(audio).reshape(-1)
    vad = StreamingVad()
    streamed = np.concatenate([vad.process(audio[i:i + 1600])[1]  # 100 ms chunks, not window-aligned
                               for i in range(0, len(audio), 1600)])
    assert len(streamed) == len(one_shot)
    assert np.abs(streamed - one_shot).max() < 1e-3


def test_detects_speech_not_silence(speech):
    _, probs = StreamingVad().process(_padded(speech))
    assert probs[:25].max() < 0.2  # leading second of silence
    assert (probs > 0.5).sum() * 32 > 2000  # well over 2 s of speech detected


def _feed(segmenter, pattern):
    """pattern: [(probability, number of 32 ms windows), ...]"""
    events = []
    for prob, n in pattern:
        events += segmenter.feed(np.zeros((n, WINDOW), np.float32), np.full(n, prob))
    return events


def test_final_after_pause():
    events = _feed(Segmenter(partial_ms=10**6), [(0.0, 20), (0.9, 40), (0.0, 30)])
    assert [kind for kind, _ in events] == ["final"]
    assert 40 <= len(events[0][1]) // WINDOW <= 9 + 40 + 6 + 1  # pre-roll + speech + short tail


def test_short_pause_does_not_split():
    events = _feed(Segmenter(partial_ms=10**6), [(0.9, 40), (0.0, 10), (0.9, 40), (0.0, 30)])
    assert [kind for kind, _ in events] == ["final"]
    assert len(events[0][1]) // WINDOW >= 90


def test_partials_while_speaking():
    events = _feed(Segmenter(partial_ms=1500), [(0.9, 150)])
    assert [kind for kind, _ in events] == ["partial"] * 3


def test_long_speech_is_split_at_max_length():
    events = _feed(Segmenter(max_ms=3200, partial_ms=10**6), [(0.9, 250)])
    assert [kind for kind, _ in events] == ["final", "final"]


def test_short_blip_is_dropped():
    assert _feed(Segmenter(), [(0.9, 3), (0.0, 30)]) == []


def test_flush_ends_utterance():
    segmenter = Segmenter(partial_ms=10**6)
    assert _feed(segmenter, [(0.9, 20)]) == []
    assert [kind for kind, _ in segmenter.flush()] == ["final"]
    assert segmenter.flush() == []

"""Assistant against the fake OpenAI-compatible server (no real API key needed)."""
import time

import pytest

from app.ai.assistant import ERROR, IDLE, NOT_SET_UP, RECENT_WORDS, SUMMARY_CHUNK_WORDS, Assistant
from app.settings import Settings
from tests.fake_llm_server import FakeLLM
from tests.test_pipeline import _wait

QUESTION = "How does the payment service handle retries?"


@pytest.fixture
def fake():
    server = FakeLLM()
    yield server
    server.close()


def _make(tmp_path, fake, **settings_values):
    settings = Settings(tmp_path / "s.ini")
    settings.set("ai/provider", "custom")
    settings.set("ai/custom/base_url", fake.base_url)
    settings.set("ai/custom/model", "fake-small")
    for key, value in settings_values.items():
        settings.set(key, value)
    assistant = Assistant(settings)
    events = {"questions": [], "partial": [], "done": [], "status": []}
    assistant.question_detected.connect(events["questions"].append)
    assistant.suggestion.connect(lambda text, done: events["done" if done else "partial"].append(text))
    assistant.status.connect(lambda state, message: events["status"].append((state, message)))
    return assistant, events


def _settle(app, seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


def test_question_is_answered_automatically_with_streaming(app, tmp_path, fake):
    fake.reply = "- **Retries** use exponential backoff with jitter\n- Idempotency keys prevent double charges"
    fake.delay = 0.04
    assistant, events = _make(tmp_path, fake, **{"ai/context": "I am a backend engineer at Acme."})
    assistant.on_transcript("Meeting", "Thanks for joining.", True)
    assistant.on_transcript("You", "Happy to be here.", True)
    assistant.on_transcript("Meeting", QUESTION, True)
    _wait(app, lambda: events["done"], timeout=10)
    assert events["questions"] == [QUESTION]
    assert events["done"] == [fake.reply]
    assert events["partial"] and all(fake.reply.startswith(p) for p in events["partial"])  # growing, in order
    request = fake.requests[-1]
    assert request["stream"] is True
    prompt = request["messages"][1]["content"]
    assert "backend engineer at Acme" in prompt and "You: Happy to be here." in prompt and "SHORT answer" in prompt
    _wait(app, lambda: assistant.state == IDLE, timeout=5)


def test_statements_partials_own_questions_and_duplicates(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.on_transcript("Meeting", "We deployed it on Kubernetes last week.", True)
    assistant.on_transcript("Meeting", "How does the", False)  # preview, not final
    assistant.on_transcript("You", "What do you think about the timeline?", True)  # my own question
    assistant.on_transcript("Meeting", QUESTION, True)
    assistant.on_transcript("Meeting", QUESTION, True)  # repeated within 60 s
    _wait(app, lambda: events["done"], timeout=10)
    _settle(app)
    assert events["questions"] == [QUESTION]
    assert len(fake.requests) == 1


def test_newer_question_cancels_older_answer(app, tmp_path, fake):
    fake.reply = " ".join(f"word{i}" for i in range(30))
    fake.delay = 0.1
    assistant, events = _make(tmp_path, fake)
    assistant.answer("First question?")
    _wait(app, lambda: events["partial"], timeout=10)
    assistant.answer("Second question?")
    _wait(app, lambda: events["done"], timeout=15)
    _settle(app, 1.0)
    assert events["done"] == [fake.reply]  # only the second answer finished
    assert '"Second question?"' in fake.requests[-1]["messages"][1]["content"]


def test_more_detail_and_talking_points(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.on_transcript("Meeting", QUESTION, True)
    _wait(app, lambda: len(events["done"]) == 1, timeout=10)
    assistant.more_detail()
    _wait(app, lambda: len(events["done"]) == 2, timeout=10)
    assert "DETAILED answer" in fake.requests[-1]["messages"][1]["content"] and QUESTION in fake.requests[-1]["messages"][1]["content"]
    assistant.talking_points()
    _wait(app, lambda: len(events["done"]) == 3, timeout=10)
    assert "talking points" in fake.requests[-1]["messages"][1]["content"]


def test_answer_last_uses_latest_meeting_line(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.on_transcript("Meeting", "I'd love to hear your thoughts on our caching strategy.", True)  # no "?"
    assert events["questions"] == []
    assistant.answer_last()
    _wait(app, lambda: events["done"], timeout=10)
    assert "caching strategy" in fake.requests[-1]["messages"][1]["content"]


def test_not_set_up_is_reported_without_a_request(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake, **{"ai/provider": "pytest-unconfigured"})
    assistant.answer(QUESTION)
    _settle(app, 0.2)
    assert events["status"][-1][0] == NOT_SET_UP and "Settings" in events["done"][-1]
    assert fake.requests == []


def test_api_error_is_reported(app, tmp_path, fake):
    fake.fail = [401]
    assistant, events = _make(tmp_path, fake)
    assistant.answer(QUESTION)
    _wait(app, lambda: events["done"], timeout=10)
    assert events["status"][-1] == (ERROR, "API key rejected. Check it in Settings > AI service.")
    assert events["done"][-1].startswith("**AI error:**")


def test_memory_is_bounded_and_summarized(app, tmp_path, fake):
    fake.reply = "- Summary: team discussed retries"
    assistant, events = _make(tmp_path, fake)
    line = " ".join(["word"] * 49) + " end."  # 50 words, not a question
    for _ in range(120):  # 6000 words
        assistant.on_transcript("You", line, True)
    _wait(app, lambda: assistant.memory.summary, timeout=10)
    _wait(app, lambda: not assistant._summarizing, timeout=10)
    assistant.on_transcript("You", line, True)  # lets the next chunk fold in
    _wait(app, lambda: not assistant._summarizing, timeout=10)
    assert assistant.memory.words <= RECENT_WORDS + SUMMARY_CHUNK_WORDS
    assistant.answer(QUESTION)
    _wait(app, lambda: events["done"], timeout=10)
    assert "Summary: team discussed retries" in fake.requests[-1]["messages"][1]["content"]

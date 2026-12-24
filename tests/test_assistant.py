"""Assistant against the fake OpenAI-compatible server (no real API key needed)."""
import time

import pytest

from app.ai.assistant import ERROR, IDLE, NOT_SET_UP, RECENT_WORDS, SUMMARY_CHUNK_WORDS, Assistant, sources_line
from app.kb.store import Hit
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
    events = {"questions": [], "partial": [], "done": [], "status": [], "answered": []}
    assistant.question_detected.connect(events["questions"].append)
    assistant.suggestion.connect(lambda text, done: events["done" if done else "partial"].append(text))
    assistant.status.connect(lambda state, message: events["status"].append((state, message)))
    assistant.answered.connect(lambda question, answer: events["answered"].append((question, answer)))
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
    assistant, events = _make(tmp_path, fake, **{"ai/answer_from": "meeting"})
    assistant.on_transcript("Meeting", "We deployed it on Kubernetes last week.", True)
    assistant.on_transcript("Meeting", "How does the", False)  # preview, not final
    assistant.on_transcript("You", "What do you think about the timeline?", True)  # my own question: "Meeting only"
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
    assert [q for q, _ in events["answered"]] == [QUESTION, QUESTION, "Talking points"]  # saved in the history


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
    assert events["answered"] == []  # errors are not saved as answers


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


class FakeKB:
    def __init__(self, hits=(), error=None):
        self.hits, self.error, self.queries = list(hits), error, []

    def search(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.hits


HITS = [Hit("design.docx", "", "Retries use exponential backoff, at most 5 attempts.", 0.9),
        Hit("faq.pdf", "page 2", "Support answers emails within 4 hours.", 0.82)]


def test_document_passages_in_prompt_and_cited_sources_shown(app, tmp_path, fake):
    fake.reply = "- We retry up to **5 times** with backoff [1]"
    assistant, events = _make(tmp_path, fake)
    assistant.kb = FakeKB(HITS)
    assistant.answer(QUESTION)
    _wait(app, lambda: events["done"], timeout=10)
    prompt = fake.requests[-1]["messages"][1]["content"]
    assert "[1] (design.docx) Retries use exponential backoff" in prompt
    assert "[2] (faq.pdf, page 2) Support answers" in prompt
    assert assistant.kb.queries == [QUESTION]
    assert events["done"] == [fake.reply + "\n\n**Sources:** [1] design.docx"]  # only what the answer cites
    assert events["answered"] == [(QUESTION, events["done"][0])]
    _wait(app, lambda: assistant.state == IDLE, timeout=5)
    assert "2 document passages checked" in events["status"][-1][1]


def test_talking_points_search_the_current_topic(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.kb = FakeKB(HITS)
    assistant.on_transcript("Meeting", "Let's talk about support response times.", True)
    assistant.talking_points()
    _wait(app, lambda: events["done"], timeout=10)
    assert "support response times" in assistant.kb.queries[-1]


def test_documents_off_or_search_failure_still_answers(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake, **{"kb/use_in_answers": False})
    assistant.kb = FakeKB(HITS)
    assistant.answer(QUESTION)
    _wait(app, lambda: events["done"], timeout=10)
    assert assistant.kb.queries == [] and "From my documents" not in fake.requests[-1]["messages"][1]["content"]

    assistant.settings.set("kb/use_in_answers", True)
    assistant.kb = FakeKB(error=RuntimeError("embedding model download failed"))
    assistant.answer("What about the database?")
    _wait(app, lambda: len(events["done"]) == 2, timeout=10)
    assert events["done"][-1] == fake.reply and assistant.kb.queries == ["What about the database?"]


def test_sources_line_ignores_numbers_that_are_not_passages():
    assert sources_line("fact [2], again [2], and [1]; bogus [7] [0]", HITS) == \
        "\n\n**Sources:** [1] design.docx · [2] faq.pdf, page 2"
    assert sources_line("no citations here", HITS) == "" and sources_line("fact [1]", []) == ""


def test_typed_questions_remember_a_few_short_exchanges(app, tmp_path, fake):
    fake.reply = "x" * 1000
    assistant, events = _make(tmp_path, fake)
    for n in range(5):
        assistant.ask(f"Typed question {n}?")
        _wait(app, lambda: len(events["answered"]) == n + 1, timeout=10)
    messages = fake.requests[-1]["messages"]
    earlier = messages[1:-1]  # between the system prompt and the current question
    assert [m["content"] for m in earlier if m["role"] == "user"] == [f"Typed question {n}?" for n in (1, 2, 3)]
    assert all(len(m["content"]) == 400 for m in earlier if m["role"] == "assistant")
    assert events["questions"][-1] == "Typed question 4?"
    assistant.on_transcript("Meeting", QUESTION, True)  # spoken questions don't send the chat history
    _wait(app, lambda: len(fake.requests) == 6, timeout=10)
    assert len(fake.requests[-1]["messages"]) == 2
    assistant.reset()
    assistant.ask("After a new meeting?")
    _wait(app, lambda: len(fake.requests) == 7, timeout=10)
    assert len(fake.requests[-1]["messages"]) == 2


def test_answers_my_own_questions_unless_meeting_only(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.on_transcript("You", "How should we split the database migration?", True)
    assert events["questions"] == ["How should we split the database migration?"]
    assistant.settings.set("ai/answer_from", "meeting")
    assistant.on_transcript("You", "Which region should we deploy to first?", True)
    assert len(events["questions"]) == 1


def test_question_heard_by_both_sources_is_answered_once(app, tmp_path, fake):
    assistant, events = _make(tmp_path, fake)
    assistant.on_transcript("Meeting", "How do you handle retries in the payment service?", True)
    assistant.on_transcript("You", "How do you handle retries in the payments service?", True)  # mic echo
    assert len(events["questions"]) == 1

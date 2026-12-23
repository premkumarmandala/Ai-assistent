"""Meeting history: storage, search, Markdown / PDF export and the recorder (summary from the fake LLM server)."""
import pytest
from pypdf import PdfReader

from app.ai.assistant import NOTES_MAX_WORDS, write_meeting_notes
from app.history.recorder import MeetingRecorder
from app.history.store import MeetingStore, export, to_markdown, transcript_text
from app.settings import Settings
from tests.fake_llm_server import FakeLLM
from tests.test_pipeline import _wait

NOTES_REPLY = """# Falcon launch planning
## Summary
The team agreed to launch Project Falcon in March.
## Key discussion points
- Retry policy for payments
## Decisions
- Launch in March
## Action items
- [ ] Write the runbook (Priya; Friday)
## Open questions
- None"""


@pytest.fixture
def fake():
    server = FakeLLM()
    server.reply = NOTES_REPLY
    yield server
    server.close()


@pytest.fixture
def store(tmp_path):
    store = MeetingStore(tmp_path / "meetings.db")
    yield store
    store.close()


def _settings(tmp_path, fake=None, **values):
    settings = Settings(tmp_path / "s.ini")
    settings.set("ai/provider", "pytest-unconfigured")  # never the real provider: its key is in Credential Manager
    if fake:
        settings.set("ai/provider", "custom")
        settings.set("ai/custom/base_url", fake.base_url)
        settings.set("ai/custom/model", "fake-small")
    for key, value in values.items():
        settings.set(key, value)
    return settings


def _meeting(store, lines=(("Meeting", "How do payment retries work?"), ("You", "We retry five times."))):
    meeting_id = store.create()
    for speaker, text in lines:
        store.add_line(meeting_id, speaker, text)
    return meeting_id


def test_store_saves_lines_answers_notes_and_deletes_everything(tmp_path, store):
    meeting_id = _meeting(store)
    store.add_answer(meeting_id, "How do payment retries work?", "- **Backoff** with jitter")
    store.update(meeting_id, notes="Ask about SLAs", summary="## Summary\nRetries.", title="Retries chat")
    meeting = store.get(meeting_id)
    assert meeting["title"] == "Retries chat" and meeting["notes"] == "Ask about SLAs"
    assert [line["text"] for line in meeting["lines"]] == ["How do payment retries work?", "We retry five times."]
    assert meeting["answers"][0]["answer"] == "- **Backoff** with jitter"
    assert meeting["ended"] >= meeting["started"]
    assert transcript_text(meeting) == "Meeting: How do payment retries work?\nYou: We retry five times."
    with pytest.raises(ValueError):
        store.update(meeting_id, started=0)  # only title / notes / summary are editable

    reopened = MeetingStore(tmp_path / "meetings.db")  # saved on disk, not just in memory
    assert reopened.get(meeting_id)["lines"][1]["text"] == "We retry five times."
    reopened.close()

    store.delete([meeting_id])
    assert store.get(meeting_id) is None
    assert store._db.execute("SELECT COUNT(*) FROM lines").fetchone()[0] == 0
    assert store._db.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 0


def test_search_covers_every_field_newest_first(store):
    first = _meeting(store, [("Meeting", "Let's talk about the Kubernetes migration.")])
    second = _meeting(store, [("Meeting", "మీ ప్రాజెక్ట్ ఏమిటి?")])
    store.add_answer(second, "What is your project?", "I built a **ledger** service.")
    third = _meeting(store, [("You", "Hello")])
    store.update(third, notes="Follow up on 50% discount_code", summary="## Decisions\n- Budget approved")

    def ids(query=""):
        return [m["id"] for m in store.meetings(query)]

    assert ids() == [third, second, first]
    listed = store.meetings()[1]
    assert (listed["line_count"], listed["answer_count"]) == (1, 1)
    assert ids("KUBERNETES") == [first]  # any case
    assert ids("ప్రాజెక్ట్") == [second]  # Telugu
    assert ids("ledger") == [second]  # answer text
    assert ids("your project") == [second]  # question text
    assert ids("budget") == [third]  # summary
    assert ids("50%") == [third] and ids("discount_code") == [third]  # % and _ are literal, not wildcards
    assert ids("5_%") == [] and ids("nothing like this") == []
    assert ids("Meeting ") == [third, second, first]  # default titles


def test_markdown_has_summary_answers_notes_and_transcript(store):
    meeting_id = _meeting(store)
    store.add_answer(meeting_id, "How do payment retries work?", "- Exponential backoff")
    store.update(meeting_id, notes="line one\nline two", summary="## Summary\nWe discussed retries.")
    markdown = to_markdown(store.get(meeting_id))
    for part in ("## Summary\nWe discussed retries.", "## Questions and AI answers", "How do payment retries work?**",
                 "- Exponential backoff", "## My notes\n\nline one  \nline two", "## Transcript",
                 "Meeting:** How do payment retries work?  \n**"):
        assert part in markdown
    empty = to_markdown(store.get(_meeting(store, [])))
    assert "No summary yet" in empty and "## Transcript" not in empty and "## Questions" not in empty


def test_export_markdown_and_pdf(app, tmp_path, store):
    meeting_id = _meeting(store, [("Meeting", "What is the launch date for Falcon?"), ("You", "మార్చిలో లాంచ్.")])
    store.update(meeting_id, title="Falcon launch", summary=NOTES_REPLY.split("\n", 1)[1])
    meeting = store.get(meeting_id)
    export(meeting, tmp_path / "m.md")
    assert (tmp_path / "m.md").read_text(encoding="utf-8") == to_markdown(meeting)
    export(meeting, tmp_path / "m.PDF")
    reader = PdfReader(tmp_path / "m.PDF")
    text = " ".join(page.extract_text() for page in reader.pages)
    assert "Falcon launch" in text and "Write the runbook" in text and "launch date for Falcon" in text
    assert reader.metadata.title == "Falcon launch"


def test_recorder_saves_meeting_and_writes_summary(app, tmp_path, store, fake):
    recorder = MeetingRecorder(store, _settings(tmp_path, fake))
    statuses = []
    recorder.summary_status.connect(lambda meeting_id, message: statuses.append((meeting_id, message)))
    recorder.on_answer("Too early?", "Ignored: no meeting yet")
    recorder.on_transcript("Meeting", "How do payment retries", False)  # preview: not saved
    recorder.on_transcript("Meeting", "", True)  # empty final
    assert recorder.meeting_id is None and store.meetings() == []

    recorder.on_transcript("Meeting", "How do payment retries work?", True)
    recorder.on_answer("How do payment retries work?", "- Backoff")
    recorder.on_transcript("You", "We retry five times.", True)
    meeting_id = recorder.meeting_id
    assert meeting_id is not None
    assert recorder.end("  Ask about SLAs  ") == meeting_id
    assert recorder.meeting_id is None
    _wait(app, lambda: len(statuses) == 2, timeout=10)
    assert statuses == [(meeting_id, "writing the summary..."), (meeting_id, "summary ready")]
    meeting = store.get(meeting_id)
    assert meeting["title"] == "Falcon launch planning"
    assert meeting["summary"].startswith("## Summary") and "- [ ] Write the runbook" in meeting["summary"]
    assert meeting["notes"] == "Ask about SLAs" and len(meeting["answers"]) == 1
    prompt = fake.requests[-1]["messages"][0]["content"]
    assert "Meeting: How do payment retries work?\nYou: We retry five times." in prompt
    assert "Ask about SLAs" in prompt and "- Backoff" not in prompt  # AI answers aren't the meeting's words

    recorder.on_transcript("Meeting", "Next meeting starts.", True)
    assert recorder.meeting_id not in (None, meeting_id)  # a new meeting


def test_recorder_edge_cases(app, tmp_path, store):
    settings = _settings(tmp_path)  # no AI service set up
    recorder = MeetingRecorder(store, settings)
    statuses = []
    recorder.summary_status.connect(lambda meeting_id, message: statuses.append(message))
    assert recorder.end("   ") is None  # nothing said, no notes: nothing saved

    notes_only = recorder.end("Remember to send the deck")
    assert store.get(notes_only)["notes"] == "Remember to send the deck"
    _wait(app, lambda: len(statuses) == 2, timeout=10)
    assert statuses[1] == "summary failed: set up an AI service in Settings > AI service"
    assert store.get(notes_only)["summary"] == ""

    recorder.on_transcript("Meeting", "First line", True)
    current = recorder.meeting_id
    recorder.delete([current])  # deleting the meeting in progress
    recorder.on_transcript("Meeting", "Second line", True)
    assert recorder.meeting_id != current and store.get(recorder.meeting_id)["lines"][0]["text"] == "Second line"

    settings.set("history/auto_summary", False)
    assert recorder.end(summarize=True) is not None and len(statuses) == 2  # no summary requested

    settings.set("history/save", False)
    recorder.on_transcript("Meeting", "Not saved", True)
    assert recorder.meeting_id is None and recorder.end("notes") is None


def test_long_meeting_keeps_its_end_and_title_is_optional(tmp_path, fake):
    settings = _settings(tmp_path, fake)
    line = "word " * 99 + "end"
    transcript = "\n".join(f"Meeting: {i} {line}" for i in range(NOTES_MAX_WORDS // 100 + 50))
    fake.reply = "## Summary\nNo title line here."
    assert write_meeting_notes(settings, transcript, "") == ("", "## Summary\nNo title line here.")
    prompt = fake.requests[-1]["messages"][0]["content"]
    assert "The start of the meeting was left out" in prompt
    assert "Meeting: 0 word" not in prompt and f"Meeting: {NOTES_MAX_WORDS // 100 + 49} word" in prompt
    assert len(prompt.split()) < NOTES_MAX_WORDS + 400

    fake.fail = [401]
    with pytest.raises(RuntimeError, match="API key"):
        write_meeting_notes(settings, "Meeting: hi", "")

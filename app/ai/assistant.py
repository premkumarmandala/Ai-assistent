"""Meeting assistant: spots questions in the live transcript and streams answers from the configured LLM.

Public methods run on the UI thread; each LLM call runs on its own worker thread and reports back through
Qt signals. A newer request cancels the one still streaming (only the latest answer matters).
"""
import logging
import re
import threading
import time
from collections import deque

from PySide6.QtCore import QObject, Signal

from app.ai import prompts
from app.ai.providers import chat, friendly_error, make_client, provider_config
from app.ai.questions import is_question

log = logging.getLogger(__name__)

IDLE, THINKING, ANSWERING, NOT_SET_UP, ERROR = "idle", "thinking", "answering", "not_set_up", "error"
RECENT_WORDS = 2500  # transcript kept verbatim in prompts
SUMMARY_CHUNK_WORDS = 1500  # older text folded into the summary at a time
DUPLICATE_SECONDS = 60
UI_UPDATE_SECONDS = 0.1  # throttle Markdown re-rendering while streaming
NOTES_MAX_WORDS = 20000  # about 2.5 hours of talk
NOTES_TIMEOUT = 120  # seconds: writing up a whole meeting takes longer than an answer
CHAT_TURNS, CHAT_ANSWER_CHARS = 3, 400  # typed follow-ups see this much history: a few hundred tokens at most
ECHO_SECONDS = 4  # the mic hears the meeting through laptop speakers: same question from both sources
CITATION = re.compile(r"\[(\d+)\]")


def sources_line(text: str, hits) -> str:
    """Markdown line naming the document passages the answer actually cites as [n]."""
    cited = sorted({int(n) for n in CITATION.findall(text) if 1 <= int(n) <= len(hits)})
    return "\n\n**Sources:** " + " · ".join(f"[{n}] {hits[n - 1].source}" for n in cited) if cited else ""


def _ready(config) -> bool:
    return bool(config["base_url"] and config["model"] and (config["key"] or not config["needs_key"]))


def write_meeting_notes(settings, transcript: str, notes: str) -> tuple[str, str]:
    """(title, Markdown notes) of a finished meeting from the configured AI service.

    Raises RuntimeError with a readable message."""
    config = provider_config(settings)
    if not _ready(config):
        raise RuntimeError("set up an AI service in Settings > AI service")
    lines, words = transcript.splitlines(), 0
    for i in range(len(lines) - 1, -1, -1):
        words += len(lines[i].split())
        if words > NOTES_MAX_WORDS:
            # shortcut: very long meetings keep only their end; summarise in parts if meetings run past ~2.5 hours
            lines = ["(The start of the meeting was left out: too long.)"] + lines[i + 1:]
            break
    prompt = prompts.MEETING_NOTES.format(notes=notes.strip() or "(none)",
                                          transcript="\n".join(lines) or "(nothing was transcribed)")
    try:
        reply = chat(make_client(config["base_url"], config["key"], timeout=NOTES_TIMEOUT), config,
                     model=config["model"], messages=[{"role": "user", "content": prompt}])
    except Exception as e:
        raise RuntimeError(friendly_error(e, config["base_url"])) from e
    text = (reply.choices[0].message.content or "").strip()
    if not text:
        raise RuntimeError("the model returned an empty summary")
    if text.startswith("# "):
        title, _, text = text.partition("\n")
        return title[2:].strip(), text.strip()
    return "", text


class Memory:
    """Meeting transcript for prompts. Old lines are folded into a summary so prompts stay bounded."""

    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self.lines, self.summary, self.words = [], "", 0

    def add(self, line: str):
        with self._lock:
            self.lines.append(line)
            self.words += len(line.split())

    def take_overflow(self) -> list[str]:
        """Remove and return the oldest lines once the transcript is well past RECENT_WORDS."""
        with self._lock:
            if self.words <= RECENT_WORDS + SUMMARY_CHUNK_WORDS:
                return []
            taken, count = [], 0
            while self.lines and count < SUMMARY_CHUNK_WORDS:
                line = self.lines.pop(0)
                taken.append(line)
                count += len(line.split())
            self.words -= count
            return taken

    def set_summary(self, summary: str):
        with self._lock:
            self.summary = summary

    def snapshot(self) -> tuple[str, str]:
        with self._lock:
            return "\n".join(self.lines), self.summary


class Assistant(QObject):
    question_detected = Signal(str)
    suggestion = Signal(str, bool)  # Markdown so far, done
    status = Signal(str, str)  # state, message
    answered = Signal(str, str)  # question (or "Talking points"), final Markdown: for the meeting history

    def __init__(self, settings, kb=None):
        super().__init__()
        self.settings, self.kb = settings, kb
        self.memory = Memory()
        self.state = IDLE
        self._request = 0  # id of the request allowed to stream; bumping it cancels older ones
        self._last_question = self._last_line = ""
        self._seen = {}  # normalised question -> time asked
        self._last_detected = ("", 0.0)  # speaker, time: for the echo check
        self._chat = deque(maxlen=CHAT_TURNS)  # (question, start of answer) of typed questions
        self._summarizing = False

    # ---------- inputs (UI thread) ----------
    def on_transcript(self, speaker: str, text: str, final: bool):
        if not final or not text:
            return
        self.memory.add(f"{speaker}: {text}")
        self._maybe_summarize()
        if speaker != "Meeting" and self.settings.get("ai/answer_from") != "both":
            return
        self._last_line = text
        if is_question(text) and not self._recently_seen(text) and not self._echo(speaker):
            self.question_detected.emit(text)
            if self.settings.get("ai/auto_answer"):
                self.answer(text)

    def answer(self, question: str, detailed: bool | None = None, typed: bool = False):
        if detailed is None:
            detailed = self.settings.get("ai/answer_length") == "detailed"
        self._last_question = question
        self._start(prompts.DETAILED if detailed else prompts.SHORT, query=question, label=question,
                    history=list(self._chat) if typed else None, question=question)

    def ask(self, question: str):
        """A question typed in the chat box: answered with the last few typed exchanges, for follow-ups."""
        question = question.strip()
        if question:
            self.question_detected.emit(question)
            self.answer(question, typed=True)

    def answer_last(self):
        """Hotkey: answer whatever the other side said last, even if it wasn't detected as a question."""
        if self._last_line:
            self.question_detected.emit(self._last_line)
            self.answer(self._last_line)
        else:
            self._set_status(IDLE, "Nothing has been said yet")

    def more_detail(self):
        if self._last_question:
            self.answer(self._last_question, detailed=True)

    def talking_points(self):
        transcript, _ = self.memory.snapshot()
        self._start(prompts.TALKING_POINTS, query=transcript[-400:], label="Talking points")  # documents on the topic

    def stop(self):
        self._request += 1
        self._set_status(IDLE, "Stopped")

    def reset(self):
        """New meeting: forget the transcript, summary and questions."""
        self.stop()
        self.memory.reset()
        self._seen.clear()
        self._chat.clear()
        self._last_detected = ("", 0.0)
        self._last_question = self._last_line = ""

    # ---------- internals ----------
    def _set_status(self, state, message):
        self.state = state
        log.info("AI %s: %s", state, message)  # status text only, never transcript content
        self.status.emit(state, message)

    def _recently_seen(self, text) -> bool:
        now, key = time.monotonic(), " ".join(text.lower().split())
        self._seen = {q: t for q, t in self._seen.items() if now - t < DUPLICATE_SECONDS}
        seen = key in self._seen
        self._seen[key] = now
        return seen

    def _echo(self, speaker) -> bool:
        """A question right after one from the other source is most likely the same one heard twice."""
        now, (last_speaker, last_time) = time.monotonic(), self._last_detected
        if last_speaker and last_speaker != speaker and now - last_time < ECHO_SECONDS:
            return True
        self._last_detected = (speaker, now)
        return False

    def _config(self):
        config = provider_config(self.settings)
        if not _ready(config):
            self._set_status(NOT_SET_UP, "Set up an AI service in Settings > AI service")
            self.suggestion.emit("**Set up an AI service** in Settings > AI service to get answers.", True)
            return None
        return config

    def _search(self, query: str) -> list:
        if not (self.kb and query.strip() and self.settings.get("kb/use_in_answers")):
            return []
        try:
            return self.kb.search(query)
        except Exception as e:  # answer without documents rather than not at all
            log.warning("Document search failed: %s", e)
            return []

    def _messages(self, task: str, hits=(), history=None) -> list[dict]:
        transcript, summary = self.memory.snapshot()
        documents = prompts.DOCUMENTS.format(passages="\n".join(
            f"[{n}] ({hit.source}) {hit.text}" for n, hit in enumerate(hits, 1))) if hits else ""
        context = prompts.CONTEXT.format(context=(self.settings.get("ai/context") or "").strip() or "(not provided)",
                                         summary=summary or "(none yet)", transcript=transcript or "(nothing yet)",
                                         documents=documents)
        earlier = [{"role": role, "content": text} for question, answer in history or ()
                   for role, text in (("user", question), ("assistant", answer))]
        return [{"role": "system", "content": prompts.SYSTEM}, *earlier,
                {"role": "user", "content": f"{context}\n\n{task}"}]

    def _start(self, template: str, query: str = "", label: str = "", history=None, **fields):
        config = self._config()
        if config is None:
            return
        self._request += 1
        self._set_status(THINKING, f"Asking {config['label']} ({config['model']})...")
        threading.Thread(target=self._stream, daemon=True,
                         args=(self._request, config, template.format(**fields), query, label, history)).start()

    def _stream(self, request_id, config, task, query, label, history=None):
        text, last_emit = "", 0.0
        try:
            hits = self._search(query)  # on this thread: the first search loads the embedding model
            if request_id != self._request:
                return
            messages = self._messages(task, hits, history)
            stream = chat(make_client(config["base_url"], config["key"]), config,
                          model=config["model"], messages=messages, stream=True)
            with stream:  # closing it on cancel stops the download
                for chunk in stream:
                    if request_id != self._request:
                        return
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if not delta:
                        continue
                    if not text:
                        self._set_status(ANSWERING, f"Answering with {config['model']}")
                    text += delta
                    if time.monotonic() - last_emit >= UI_UPDATE_SECONDS:
                        self.suggestion.emit(text, False)
                        last_emit = time.monotonic()
            if request_id == self._request:
                final = (text or "_(the model returned an empty answer)_") + sources_line(text, hits)
                self.suggestion.emit(final, True)
                if text:
                    self.answered.emit(label, final)
                    if history is not None:  # a typed question: remember it for follow-ups
                        self._chat.append((label, text[:CHAT_ANSWER_CHARS]))
                checked = f" ({len(hits)} document passages checked)" if hits else ""
                self._set_status(IDLE, f"Answered with {config['model']}{checked}")
        except Exception as e:
            if request_id != self._request:
                return  # cancelled; its error no longer matters
            message = friendly_error(e, config["base_url"])
            log.warning("AI request failed: %s", message)
            self._set_status(ERROR, message)
            self.suggestion.emit(f"**AI error:** {message}", True)

    def _maybe_summarize(self):
        if self._summarizing:
            return
        old_lines = self.memory.take_overflow()
        if not old_lines:
            return
        config = provider_config(self.settings)
        if not config["model"] or (config["needs_key"] and not config["key"]):
            return  # no AI configured: old lines are simply dropped, keeping memory bounded
        self._summarizing = True
        threading.Thread(target=self._summarize, args=(config, old_lines), daemon=True).start()

    def _summarize(self, config, old_lines):
        try:
            _, summary = self.memory.snapshot()
            prompt = prompts.SUMMARY.format(summary=summary or "(empty)", transcript="\n".join(old_lines))
            reply = chat(make_client(config["base_url"], config["key"]), config,
                         model=config["model"], messages=[{"role": "user", "content": prompt}])
            self.memory.set_summary((reply.choices[0].message.content or "").strip())
        except Exception as e:
            log.warning("Meeting summary update failed: %s", friendly_error(e, config["base_url"]))
        finally:
            self._summarizing = False

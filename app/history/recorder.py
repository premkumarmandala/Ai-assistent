"""Saves the live meeting as it happens (a crash loses at most one line) and has it summarised when it ends."""
import logging
import threading

from PySide6.QtCore import QObject, Signal

from app.ai.assistant import write_meeting_notes
from app.history.store import transcript_text

log = logging.getLogger(__name__)


class MeetingRecorder(QObject):
    summary_status = Signal(int, str)  # meeting id, message

    def __init__(self, store, settings):
        super().__init__()
        self.store, self.settings = store, settings
        self.meeting_id = None  # created by the first line, so a session where nothing was said leaves nothing
        self._summarizing = set()

    # ---------- inputs (UI thread) ----------
    def on_transcript(self, speaker: str, text: str, final: bool):
        if not (final and text and self.settings.get("history/save")):
            return
        if self.meeting_id is None:
            self.meeting_id = self.store.create()
            log.info("Saving meeting %s", self.meeting_id)
        self.store.add_line(self.meeting_id, speaker, text)

    def on_answer(self, question: str, answer: str):
        if self.meeting_id is not None and self.settings.get("history/save"):
            self.store.add_answer(self.meeting_id, question, answer)

    def end(self, notes: str = "", summarize: bool = True) -> int | None:
        """Close the current meeting and save the notes with it. Returns its id, or None if nothing was saved."""
        meeting_id, self.meeting_id = self.meeting_id, None
        notes = notes.strip()
        if meeting_id is None and notes and self.settings.get("history/save"):
            meeting_id = self.store.create()  # notes typed but nothing said: still worth keeping
        if meeting_id is None:
            return None
        if notes:
            self.store.update(meeting_id, notes=notes)
        if summarize and self.settings.get("history/auto_summary"):
            self.summarize(meeting_id)
        return meeting_id

    def delete(self, meeting_ids):
        if self.meeting_id in meeting_ids:
            self.meeting_id = None  # deleting the meeting in progress: the next line starts a new one
        self.store.delete(meeting_ids)

    def summarize(self, meeting_id: int):
        if meeting_id in self._summarizing:
            return
        self._summarizing.add(meeting_id)
        self.summary_status.emit(meeting_id, "writing the summary...")
        threading.Thread(target=self._summarize, args=(meeting_id,), daemon=True).start()

    # ---------- worker thread ----------
    def _summarize(self, meeting_id):
        try:
            meeting = self.store.get(meeting_id)
            if meeting is None:
                return  # deleted meanwhile
            title, summary = write_meeting_notes(self.settings, transcript_text(meeting), meeting["notes"])
            self.store.update(meeting_id, summary=summary, **({"title": title} if title else {}))
            message = "summary ready"
        except Exception as e:
            log.warning("Meeting summary failed: %s", e)  # readable reason only, never transcript content
            message = f"summary failed: {e}"
        finally:
            self._summarizing.discard(meeting_id)
        self.summary_status.emit(meeting_id, message)

"""Meeting history: each meeting's transcript, AI answers, notes and summary in one SQLite file.

shortcut: search is a LIKE scan over all saved text (fine for thousands of meetings); move to SQLite FTS5 if it
ever gets slow.
"""
import sqlite3
import threading
import time
from pathlib import Path

from PySide6.QtGui import QPageSize, QPdfWriter, QTextDocument

SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (  -- AUTOINCREMENT: ids are never reused, so a late summary of a
    -- deleted meeting can't land on a new one
    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, started REAL NOT NULL, ended REAL NOT NULL,
    notes TEXT NOT NULL DEFAULT '', summary TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS lines (
    id INTEGER PRIMARY KEY, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    time REAL NOT NULL, speaker TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY, meeting_id INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    time REAL NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS lines_by_meeting ON lines(meeting_id);
CREATE INDEX IF NOT EXISTS answers_by_meeting ON answers(meeting_id);
"""
EDITABLE = {"title", "notes", "summary"}

SEARCH = """
SELECT m.*, (SELECT COUNT(*) FROM lines WHERE meeting_id = m.id) AS line_count,
       (SELECT COUNT(*) FROM answers WHERE meeting_id = m.id) AS answer_count
FROM meetings m
WHERE :all OR m.title LIKE :p ESCAPE '!' OR m.notes LIKE :p ESCAPE '!' OR m.summary LIKE :p ESCAPE '!'
   OR EXISTS (SELECT 1 FROM lines WHERE meeting_id = m.id AND text LIKE :p ESCAPE '!')
   OR EXISTS (SELECT 1 FROM answers WHERE meeting_id = m.id
              AND (question LIKE :p ESCAPE '!' OR answer LIKE :p ESCAPE '!'))
ORDER BY m.started DESC
"""


class MeetingStore:
    """Thread-safe: lines are saved on the UI thread while a summary is written on another."""

    def __init__(self, db_path):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def create(self) -> int:
        now = time.time()
        title = "Meeting " + time.strftime("%d %b %Y %H:%M", time.localtime(now))
        with self._lock, self._db:
            return self._db.execute("INSERT INTO meetings (title, started, ended) VALUES (?, ?, ?)",
                                    (title, now, now)).lastrowid

    def add_line(self, meeting_id: int, speaker: str, text: str):
        self._add("INSERT INTO lines (meeting_id, time, speaker, text) VALUES (?, ?, ?, ?)", meeting_id, speaker, text)

    def add_answer(self, meeting_id: int, question: str, answer: str):
        self._add("INSERT INTO answers (meeting_id, time, question, answer) VALUES (?, ?, ?, ?)",
                  meeting_id, question, answer)

    def _add(self, sql, meeting_id, *values):
        now = time.time()
        with self._lock, self._db:  # one transaction: committed at once, so a crash loses at most this line
            self._db.execute(sql, (meeting_id, now, *values))
            self._db.execute("UPDATE meetings SET ended = ? WHERE id = ?", (now, meeting_id))

    def update(self, meeting_id: int, **fields):
        if not fields or not set(fields) <= EDITABLE:
            raise ValueError(f"can only update {sorted(EDITABLE)}")
        columns = ", ".join(f"{name} = ?" for name in fields)
        with self._lock, self._db:
            self._db.execute(f"UPDATE meetings SET {columns} WHERE id = ?", (*fields.values(), meeting_id))

    def meetings(self, query: str = "") -> list[dict]:
        """Newest first. A query matches title, summary, notes, transcript, questions and answers (any case)."""
        query = query.strip()
        pattern = "%" + query.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
        with self._lock:
            return [dict(row) for row in self._db.execute(SEARCH, {"all": not query, "p": pattern})]

    def get(self, meeting_id: int) -> dict | None:
        """The meeting with its "lines" and "answers" (oldest first), or None if it was deleted."""
        with self._lock:
            row = self._db.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
            if row is None:
                return None
            meeting = dict(row)
            for table in ("lines", "answers"):
                meeting[table] = [dict(r) for r in self._db.execute(
                    f"SELECT * FROM {table} WHERE meeting_id = ? ORDER BY id", (meeting_id,))]
            return meeting

    def delete(self, meeting_ids):
        with self._lock, self._db:
            self._db.executemany("DELETE FROM meetings WHERE id = ?", [(i,) for i in meeting_ids])

    def close(self):
        with self._lock:
            self._db.close()


def transcript_text(meeting: dict) -> str:
    return "\n".join(f"{line['speaker']}: {line['text']}" for line in meeting["lines"])


def _clock(t: float) -> str:
    return time.strftime("%H:%M", time.localtime(t))


def to_markdown(meeting: dict) -> str:
    """The whole meeting as one Markdown document: shown on the History page and exported."""
    minutes = round((meeting["ended"] - meeting["started"]) / 60)
    day = time.strftime("%A %d %B %Y", time.localtime(meeting["started"]))
    parts = [f"# {meeting['title']}",
             f"{day}, {_clock(meeting['started'])} - {_clock(meeting['ended'])} ({minutes} min)",
             meeting["summary"] or "_No summary yet: select the meeting and click Summarize._"]
    if meeting["answers"]:
        parts.append("## Questions and AI answers")
        parts += [f"**{_clock(a['time'])} - {a['question']}**\n\n{a['answer']}" for a in meeting["answers"]]
    if meeting["notes"].strip():
        parts += ["## My notes", meeting["notes"].strip().replace("\n", "  \n")]  # keep the user's line breaks
    if meeting["lines"]:
        parts += ["## Transcript", "  \n".join(f"**{_clock(line['time'])} {line['speaker']}:** {line['text']}"
                                               for line in meeting["lines"])]
    return "\n\n".join(parts) + "\n"


def export(meeting: dict, path) -> None:
    """Write the meeting as PDF or Markdown, chosen by the file extension."""
    path, markdown = Path(path), to_markdown(meeting)
    if path.suffix.lower() != ".pdf":
        path.write_text(markdown, encoding="utf-8")
        return
    document = QTextDocument()
    document.setMarkdown(markdown)
    writer = QPdfWriter(str(path))
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setTitle(meeting["title"])
    document.print_(writer)

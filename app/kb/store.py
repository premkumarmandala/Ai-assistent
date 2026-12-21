"""Knowledge base: documents, their passages and embeddings in one SQLite file; search is an exact cosine
similarity over all passages in memory.

shortcut: brute-force numpy search (~5 ms for 10k passages); switch to FAISS if a knowledge base ever grows past
~200k passages. Embeddings are tied to the embedder's model: changing it means re-adding the documents.
"""
import hashlib
import logging
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.kb.documents import SUPPORTED, chunk, extract

log = logging.getLogger(__name__)

TOP_K = 4
# multilingual-e5 scores bunch up: related passages measured 0.80-0.90, unrelated ones 0.75-0.83. The cut-off only
# drops clear misses; the AI is told to ignore passages that don't answer the question, and only cited ones are shown.
MIN_SCORE = 0.80

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL, parts INTEGER NOT NULL, passages INTEGER NOT NULL, added REAL NOT NULL);
CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    location TEXT NOT NULL, text TEXT NOT NULL, embedding BLOB NOT NULL);
"""


@dataclass
class Hit:
    name: str  # file name
    location: str  # "page 3", "slide 2" or ""
    text: str
    score: float

    @property
    def source(self) -> str:
        return f"{self.name}, {self.location}" if self.location else self.name


class KnowledgeBase:
    """Thread-safe. The embedder is created on first use (it takes seconds), never on an empty knowledge base."""

    def __init__(self, db_path, embedder_factory):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        self._lock = threading.RLock()
        self._embedder_lock = threading.Lock()
        self._embedder_factory, self._embedder = embedder_factory, None
        self._index = None  # (vectors, rows) cache of all passages; None = reload

    def embedder(self):
        with self._embedder_lock:
            if self._embedder is None:
                self._embedder = self._embedder_factory()
            return self._embedder

    def preload(self):
        """Load the embedding model in the background so the first answer isn't delayed (no-op when empty)."""
        if self.documents():
            threading.Thread(target=self.embedder, daemon=True).start()

    def documents(self) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, name, path, kind, parts, passages, added FROM documents ORDER BY added").fetchall()
        return [dict(zip(("id", "name", "path", "kind", "parts", "passages", "added"), row)) for row in rows]

    def add(self, path, progress=None) -> dict:
        """Index a file. progress(message, done, total) is called from this thread. Raises ValueError with a
        readable reason. Adding a changed version of a file already added (same path) replaces it."""
        path = Path(path).resolve()
        report = progress or (lambda message, done, total: None)
        report(f"Reading {path.name}...", 0, 0)
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        with self._lock:
            same = self._db.execute("SELECT name FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        if same:
            raise ValueError(f"already in the knowledge base (as {same[0]})")
        parts = extract(path)
        passages = [(where, piece) for where, text in parts for piece in chunk(text)]
        if self._embedder is None:
            report("Loading the embedding model (the first time it downloads about 490 MB)...", 0, 0)
        embedder = self.embedder()
        vectors = []
        for start in range(0, len(passages), 16):
            report(f"Indexing {path.name}...", start, len(passages))
            vectors.append(embedder.embed([text for _, text in passages[start:start + 16]]))
        vectors = np.vstack(vectors)
        with self._lock, self._db:  # one transaction: a crash never leaves half a document
            self._db.execute("DELETE FROM documents WHERE path = ?", (str(path),))
            doc_id = self._db.execute(
                "INSERT INTO documents (name, path, sha256, kind, parts, passages, added) VALUES (?,?,?,?,?,?,?)",
                (path.name, str(path), sha256, SUPPORTED[path.suffix.lower()], len(parts), len(passages),
                 time.time())).lastrowid
            self._db.executemany("INSERT INTO chunks (doc_id, location, text, embedding) VALUES (?,?,?,?)",
                                 [(doc_id, where, text, vector.tobytes())
                                  for (where, text), vector in zip(passages, vectors)])
            self._index = None
        log.info("Knowledge base: added a %s with %d passages", SUPPORTED[path.suffix.lower()], len(passages))
        return {"id": doc_id, "name": path.name, "passages": len(passages), "parts": len(parts)}

    def remove(self, doc_id: int):
        with self._lock, self._db:
            self._db.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            self._index = None

    def search(self, query: str, k: int = TOP_K, min_score: float = MIN_SCORE) -> list[Hit]:
        vectors, rows = self._load_index()
        if not rows or not query.strip():
            return []
        scores = vectors @ self.embedder().embed([query], query=True)[0]
        best = np.argsort(-scores)[:k]
        return [Hit(*rows[i], float(scores[i])) for i in best if scores[i] >= min_score]

    def _load_index(self):
        with self._lock:
            if self._index is None:
                rows = self._db.execute("SELECT d.name, c.location, c.text, c.embedding FROM chunks c "
                                        "JOIN documents d ON d.id = c.doc_id").fetchall()
                vectors = (np.vstack([np.frombuffer(r[3], np.float32) for r in rows]) if rows
                           else np.zeros((0, 0), np.float32))
                self._index = (vectors, [r[:3] for r in rows])
            return self._index

    def close(self):
        with self._lock:
            self._db.close()

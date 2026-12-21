"""Knowledge base with the real embedding model (loaded once, ~490 MB in models/)."""
import shutil

import pytest

from app.kb.embedder import Embedder
from app.kb.store import KnowledgeBase
from app.settings import MODELS_DIR
from tests.conftest import DATA

DOCS = ["kb_design.docx", "kb_faq.pdf", "kb_pitch.pptx"]


@pytest.fixture(scope="module")
def embedder():
    return Embedder(MODELS_DIR)


@pytest.fixture
def kb(tmp_path, embedder):
    for name in DOCS:
        shutil.copy(DATA / name, tmp_path / name)
    base = KnowledgeBase(tmp_path / "kb.db", lambda: embedder)
    for name in DOCS:
        base.add(tmp_path / name)
    yield base
    base.close()


def _never():
    raise AssertionError("the embedding model must not load for an empty knowledge base")


def test_empty_knowledge_base_does_not_load_the_model(tmp_path):
    base = KnowledgeBase(tmp_path / "kb.db", _never)
    assert base.documents() == [] and base.search("anything") == []
    base.preload()


@pytest.mark.parametrize("query, source, words", [
    ("How does the payment service handle retries when the bank is down?", "kb_design.docx", "backoff"),
    ("What does the business plan cost?", "kb_pitch.pptx, slide 3", "199 dollars"),
    ("Is customer data encrypted?", "kb_faq.pdf, page 1", "AES-256"),
    ("How fast do you answer support emails?", "kb_faq.pdf, page 2", "4 hours"),
    ("What is on the roadmap for next quarter?", "kb_pitch.pptx, slide 2", "mobile SDK"),
    ("డేటా ఎన్‌క్రిప్ట్ చేయబడిందా?", "kb_faq.pdf, page 1", "AES-256"),  # Telugu question, English document
    ("Who owns the ledger service?", "kb_design.docx", "Priya Nair"),  # Word table
    ("Which database do you use?", "kb_design.docx", "PostgreSQL 16"),
])
def test_search_finds_the_right_passage_and_source(kb, query, source, words):
    hits = kb.search(query)
    assert hits, f"nothing found for {query!r}"
    assert hits[0].source == source and words in " ".join(hits[0].text.split())
    assert hits == sorted(hits, key=lambda h: -h.score)


@pytest.mark.parametrize("query", ["What's the weather like in Hyderabad?", "మీ పేరు ఏమిటి?"])
def test_unrelated_question_finds_nothing(kb, query):
    # loosely related small talk can still pass the cut-off; the AI then ignores it (see store.MIN_SCORE)
    assert kb.search(query) == []


def test_documents_listed_and_removed(kb):
    docs = {d["name"]: d for d in kb.documents()}
    assert set(docs) == set(DOCS)
    assert docs["kb_pitch.pptx"]["kind"] == "PowerPoint" and docs["kb_pitch.pptx"]["parts"] == 3
    kb.remove(docs["kb_faq.pdf"]["id"])
    assert "kb_faq.pdf" not in {d["name"] for d in kb.documents()}
    assert all(h.name != "kb_faq.pdf" for h in kb.search("Is customer data encrypted?", min_score=0))
    left = kb._db.execute("SELECT COUNT(*) FROM chunks WHERE doc_id = ?", (docs["kb_faq.pdf"]["id"],)).fetchone()
    assert left == (0,)  # passages deleted with the document


def test_duplicate_rejected_and_changed_file_replaced(kb, tmp_path):
    with pytest.raises(ValueError, match="already in the knowledge base"):
        kb.add(tmp_path / "kb_faq.pdf")
    copy = tmp_path / "copy.pdf"
    shutil.copy(tmp_path / "kb_faq.pdf", copy)
    with pytest.raises(ValueError, match="as kb_faq.pdf"):
        kb.add(copy)

    notes = tmp_path / "notes.txt"
    notes.write_text("The staging server is called Kestrel.", encoding="utf-8")
    kb.add(notes)
    notes.write_text("The staging server is called Osprey.", encoding="utf-8")
    kb.add(notes)  # same path, new content: replaces
    assert [d["name"] for d in kb.documents()].count("notes.txt") == 1
    assert "Osprey" in kb.search("What is the staging server called?")[0].text


def test_saved_between_runs(kb, tmp_path, embedder):
    kb.close()
    reopened = KnowledgeBase(tmp_path / "kb.db", lambda: embedder)
    assert len(reopened.documents()) == 3
    assert reopened.search("Is customer data encrypted?")[0].source == "kb_faq.pdf, page 1"
    reopened.close()


def test_progress_reported(tmp_path, embedder):
    base = KnowledgeBase(tmp_path / "kb.db", lambda: embedder)
    calls = []
    result = base.add(DATA / "kb_design.docx", progress=lambda *args: calls.append(args))
    assert result["passages"] >= 1 and calls[0][0].startswith("Reading kb_design.docx")
    assert any(message.startswith("Indexing") for message, _, _ in calls)
    base.close()

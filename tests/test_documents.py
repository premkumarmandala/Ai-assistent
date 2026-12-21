"""Text extraction and chunking. kb_*.docx/.pptx/.pdf were made with Word and PowerPoint (fictional content)."""
import re
import zipfile

import pytest
from PIL import Image

from app.kb.documents import chunk, extract
from tests.conftest import DATA


def test_docx_text_including_table():
    [(where, text)] = extract(DATA / "kb_design.docx")
    assert where == ""
    assert "exponential backoff" in text and "PostgreSQL 16" in text
    assert "Ledger service" in text and "Priya Nair" in text  # table cells


def test_pdf_pages():
    parts = extract(DATA / "kb_faq.pdf")
    assert [where for where, _ in parts] == ["page 1", "page 2"]
    assert "AES-256" in parts[0][1] and "24/7" in parts[1][1]


def test_pptx_slides_in_show_order_with_notes():
    parts = extract(DATA / "kb_pitch.pptx")
    assert [where for where, _ in parts] == ["slide 1", "slide 2", "slide 3"]
    assert parts[1][1].startswith("Roadmap")
    assert parts[2][1].startswith("Pricing") and "Speaker notes: Mention the 20 percent discount" in parts[2][1]
    assert "Speaker notes" not in parts[0][1]


def test_pptx_order_comes_from_presentation_not_file_names(tmp_path):
    """Reverse the slide list in presentation.xml: slide numbers must follow it, not slideN.xml names."""
    source, target = DATA / "kb_pitch.pptx", tmp_path / "reordered.pptx"
    with zipfile.ZipFile(source) as z, zipfile.ZipFile(target, "w") as out:
        for item in z.infolist():
            data = z.read(item)
            if item.filename == "ppt/presentation.xml":
                ids = re.findall(rb"<p:sldId [^>]*/>", data)
                data = data.replace(b"".join(ids), b"".join(reversed(ids)))
            out.writestr(item, data)
    titles = [text.split("\n")[0] for _, text in extract(target)]
    assert titles == ["Pricing", "Roadmap", "Project Falcon"]


def test_text_and_markdown(tmp_path):
    (tmp_path / "notes.md").write_text("# Notes\nతెలుగు text works too", encoding="utf-8")
    assert extract(tmp_path / "notes.md") == [("", "# Notes\nతెలుగు text works too")]


@pytest.mark.parametrize("name, content, message", [
    ("old.doc", b"x", "not supported"),
    ("broken.docx", b"this is not a zip file", "may be damaged"),
    ("broken.pdf", b"%PDF-1.7 garbage", "may be damaged"),
    ("empty.txt", b"   \n ", "no text found"),
])
def test_readable_errors(tmp_path, name, content, message):
    (tmp_path / name).write_bytes(content)
    with pytest.raises(ValueError, match=message):
        extract(tmp_path / name)


def test_scanned_pdf_has_no_text(tmp_path):
    Image.new("RGB", (600, 800), "white").save(tmp_path / "scan.pdf")
    with pytest.raises(ValueError, match="scanned PDF"):
        extract(tmp_path / "scan.pdf")


def test_password_protected_pdf(tmp_path):
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(DATA / "kb_faq.pdf"))
    writer.encrypt(user_password="secret", algorithm="RC4-128")
    writer.write(tmp_path / "locked.pdf")
    with pytest.raises(ValueError, match="protected"):
        extract(tmp_path / "locked.pdf")


def test_chunks_cover_text_with_overlap():
    words = [f"w{i}" for i in range(1000)]
    pieces = chunk(" ".join(words), size=200, overlap=50)
    assert all(len(p) <= 200 for p in pieces)
    assert pieces[0].split()[0] == "w0" and pieces[-1].split()[-1] == "w999"
    for a, b in zip(pieces, pieces[1:]):
        shared = set(a.split()) & set(b.split())
        assert 40 <= sum(len(w) + 1 for w in shared) <= 60  # ~overlap characters repeated
    assert chunk("short text") == ["short text"]
    assert chunk("") == [] and chunk(" \n\n ") == []
    assert chunk("x" * 5000, size=100) == ["x" * 5000]  # one giant "word" is kept, not looped on


def test_chunks_keep_paragraphs_whole():
    paragraphs = [f"Paragraph {i}: " + "word " * 15 for i in range(6)]  # ~90 characters each
    pieces = chunk("\n\n".join(paragraphs), size=200)
    assert len(pieces) == 3 and all(len(p) <= 200 for p in pieces)
    assert pieces[0] == "\n".join(" ".join(p.split()) for p in paragraphs[:2])  # never cut mid-paragraph
    long = "intro\n" + "long " * 100 + "\noutro"
    assert chunk(long, size=100, overlap=20)[0] == "intro" and chunk(long, size=100, overlap=20)[-1] == "outro"

"""Text extraction and chunking for the knowledge base. PDF via pypdf; DOCX and PPTX are zip files of XML, read
with the standard library (covers tables, text boxes, slide order and speaker notes without extra packages)."""
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

SUPPORTED = {".pdf": "PDF", ".docx": "Word", ".pptx": "PowerPoint", ".txt": "Text", ".md": "Markdown"}
# ~100 tokens, well under the embedder's 512 in English and Telugu: matched questions best of 400/500/600/1000 here
CHUNK_CHARS, OVERLAP_CHARS = 400, 80
MAX_XML_BYTES = 100_000_000  # zip-bomb guard: no real document part is this big

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def extract(path) -> list[tuple[str, str]]:
    """[(location, text)], e.g. ("page 3", ...) or ("slide 2", ...); location is "" for Word and text files.
    Raises ValueError with a reason a user can act on."""
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED:
        raise ValueError(f"{path.suffix or 'files without an extension'} is not supported: "
                         f"use PDF, DOCX, PPTX, TXT or MD (old .doc / .ppt: save as the new format first)")
    try:
        if ext == ".pdf":
            parts = _pdf(path)
        elif ext in (".docx", ".pptx"):
            with zipfile.ZipFile(path) as z:
                parts = _docx(z) if ext == ".docx" else _pptx(z)
        else:
            parts = [("", path.read_text(encoding="utf-8", errors="replace"))]
    except (ValueError, OSError):
        raise
    except Exception as e:  # corrupt zip / XML / PDF structure
        raise ValueError(f"could not read it as a {SUPPORTED[ext]} file; it may be damaged ({type(e).__name__})") from e
    parts = [(where, text.strip()) for where, text in parts if text.strip()]
    if not parts:
        raise ValueError("no text found" + (" (a scanned PDF? Text in images is not read)" if ext == ".pdf" else ""))
    return parts


def chunk(text: str, size: int = CHUNK_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Pack whole lines / paragraphs into pieces of up to ~size characters (one topic per piece matches questions
    better). A paragraph longer than that is split on words, with ~overlap characters repeated between pieces so
    a sentence cut at a boundary is still whole in one of them."""
    pieces, current = [], ""
    for paragraph in text.split("\n"):
        paragraph = " ".join(paragraph.split())
        if not paragraph:
            continue
        if current and len(current) + 1 + len(paragraph) > size:
            pieces.append(current)
            current = ""
        if len(paragraph) > size:
            pieces.extend(_windows(paragraph, size, overlap))
        else:
            current = f"{current}\n{paragraph}" if current else paragraph
    return pieces + [current] if current else pieces


def _windows(text: str, size: int, overlap: int) -> list[str]:
    words = text.split()
    chunks, start = [], 0
    while start < len(words):
        end, length = start, 0
        while end < len(words) and (end == start or length + len(words[end]) < size):
            length += len(words[end]) + 1
            end += 1
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        back, length = end, 0
        while back > start + 1 and length < overlap:
            back -= 1
            length += len(words[back]) + 1
        start = back
    return chunks


def _pdf(path):
    from pypdf import PdfReader
    from pypdf.errors import DependencyError

    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            opened = reader.decrypt("")  # many PDFs only restrict editing: the empty password opens them
        except DependencyError:  # AES needs the 'cryptography' package, which we don't ship
            opened = False
        if not opened:
            raise ValueError("the PDF is protected: open it and print to 'Microsoft Print to PDF' to make a copy "
                             "that can be read")
    return [(f"page {n}", page.extract_text() or "") for n, page in enumerate(reader.pages, 1)]


def _xml(z: zipfile.ZipFile, name: str):
    if z.getinfo(name).file_size > MAX_XML_BYTES:
        raise ValueError(f"{name} inside the file is unreasonably large")
    return ET.fromstring(z.read(name))


def _paragraphs(root, para, text) -> str:
    return "\n".join("".join(t.text or "" for t in p.iter(text)) for p in root.iter(para))


def _docx(z):
    return [("", _paragraphs(_xml(z, "word/document.xml"), W + "p", W + "t"))]


def _rels(z, name) -> dict[str, tuple[str, str]]:
    """Relationship id -> (type, zip path) for a part, e.g. ppt/slides/slide1.xml."""
    folder, file = name.rsplit("/", 1)
    rels_name = f"{folder}/_rels/{file}.rels"
    if rels_name not in z.namelist():
        return {}
    result = {}
    for rel in _xml(z, rels_name).iter(REL + "Relationship"):
        target = rel.get("Target", "")
        parts = target.lstrip("/").split("/") if target.startswith("/") else folder.split("/") + target.split("/")
        resolved = []
        for part in parts:
            if part == "..":
                resolved.pop()
            elif part not in ("", "."):
                resolved.append(part)
        result[rel.get("Id")] = (rel.get("Type", "").rsplit("/", 1)[-1], "/".join(resolved))
    return result


def _pptx(z):
    presentation = "ppt/presentation.xml"
    rels = _rels(z, presentation)
    parts = []
    # presentation.xml lists slides in show order; slideN.xml file numbers can differ after reordering
    for number, slide_id in enumerate(_xml(z, presentation).iter(P + "sldId"), 1):
        slide = rels[slide_id.get(R + "id")][1]
        text = _paragraphs(_xml(z, slide), A + "p", A + "t")
        notes = [path for kind, path in _rels(z, slide).values() if kind == "notesSlide"]
        if notes:
            body = [sp for sp in _xml(z, notes[0]).iter(P + "sp")
                    if any(ph.get("type") == "body" for ph in sp.iter(P + "ph"))]  # skip slide-number/image parts
            note_text = "\n".join(_paragraphs(sp, A + "p", A + "t") for sp in body).strip()
            if note_text:
                text += f"\nSpeaker notes: {note_text}"
        parts.append((f"slide {number}", text))
    return parts

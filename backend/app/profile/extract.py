import io
import re

from docx import Document
from pypdf import PdfReader

MAX_BYTES = 5 * 1024 * 1024


class CVError(ValueError):
    """A problem with the uploaded file, safe to show to the user."""


def extract_text(filename: str, data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise CVError("The file is larger than 5 MB.")
    name = filename.lower()
    if not name.endswith((".pdf", ".docx")):
        raise CVError("Upload a PDF or DOCX file.")
    try:
        if name.endswith(".pdf"):
            text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        else:
            document = Document(io.BytesIO(data))
            lines = [p.text for p in document.paragraphs]
            # many CV templates lay everything out in tables
            lines += [c.text for t in document.tables for r in t.rows for c in r.cells]
            text = "\n".join(lines)
    except Exception as exc:
        raise CVError("The file could not be read. It may be damaged or password protected.") from exc
    text = text.strip()
    if len(text) < 100:
        raise CVError("Almost no text found. A scanned image will not work; export a text PDF.")
    return text


def redact(text: str) -> str:
    """Remove contact details before the text leaves this machine."""
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[email]", text)
    text = re.sub(r"(https?://|www\.)\S+|\b(linkedin|github)\.com/\S+", "[link]", text, flags=re.I)

    def phone(match):
        value = match.group()
        digits = sum(c.isdigit() for c in value)
        year_range = re.fullmatch(r"\s*(19|20)\d\d\s*[-–]\s*(19|20)\d\d\s*", value)
        return "[phone]" if digits >= 8 and not year_range else value

    return re.sub(r"\+?\(?\d[\d ().\-–]{6,}\d", phone, text)

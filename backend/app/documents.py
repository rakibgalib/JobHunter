"""Documents you give the assistant (contracts, receipts, notes), searched by keyword."""
import re

from fastapi import APIRouter, HTTPException, UploadFile
from sqlalchemy import select

from .db import Doc
from .profile.extract import MAX_BYTES, CVError, extract_text
from .queries import columns

CHUNK, STEP = 900, 700
MAX_DOCS = 200


def read(filename: str, data: bytes) -> str:
    if filename.lower().endswith((".txt", ".md")):
        if len(data) > MAX_BYTES:
            raise CVError("The file is larger than 5 MB.")
        text = data.decode("utf-8", errors="replace").strip()
        if not text:
            raise CVError("The file is empty.")
        return text
    return extract_text(filename, data)


def add(session, name: str, text: str) -> Doc:
    if session.query(Doc).count() >= MAX_DOCS:
        raise ValueError(f"Keep at most {MAX_DOCS} documents; delete some first.")
    doc = Doc(name=name[:200], text=text)
    session.add(doc)
    session.commit()
    return doc


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if len(w) >= 3]


def search(session, query: str, limit: int = 4) -> list[dict]:
    """The best-matching passages. Words that start with a query word count too, so 'renew' finds 'renewal'."""
    wanted = set(_words(query))
    if not wanted:
        return []
    found = []
    for doc in session.scalars(select(Doc)):
        for start in range(0, max(len(doc.text), 1), STEP):
            chunk = doc.text[start:start + CHUNK]
            words = _words(chunk)
            score = sum(1 for w in words if any(w.startswith(q) for q in wanted))
            hit = len({q for q in wanted if any(w.startswith(q) for w in words)})
            if hit:
                found.append((hit, score, doc, chunk.strip()))
    found.sort(key=lambda r: (-r[0], -r[1]))
    return [{"document": d.name, "document_id": d.id, "passage": text} for _, _, d, text in found[:limit]]


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api/documents")

    @api.get("")
    def listing():
        with sessions() as session:
            return [columns(d, skip=("text",)) | {"characters": len(d.text)} for d in session.scalars(select(Doc).order_by(Doc.id.desc()))]

    @api.post("", status_code=201)
    def upload(file: UploadFile):
        data = file.file.read(MAX_BYTES + 1)
        try:
            text = read(file.filename or "", data)
        except CVError as exc:
            raise HTTPException(400, str(exc)) from exc
        with sessions() as session:
            try:
                doc = add(session, file.filename or "document", text)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            return columns(doc, skip=("text",)) | {"characters": len(text)}

    @api.get("/search")
    def find(q: str):
        with sessions() as session:
            return search(session, q)

    @api.delete("/{doc_id}", status_code=204)
    def delete(doc_id: int):
        with sessions() as session:
            if doc := session.get(Doc, doc_id):
                session.delete(doc)
                session.commit()

    return api

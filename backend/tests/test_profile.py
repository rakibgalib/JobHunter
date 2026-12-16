import io
from types import SimpleNamespace

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.db import make_session_factory
from app.main import create_app
from app.profile import claude, keywords
from app.profile.extract import CVError, extract_text, redact

CV = (
    "Sam Example. sam@example.com +1 (555) 123-4567 linkedin.com/in/sam\n"
    "Backend work 2019 - 2023 using Python, Django, SQL and Docker. Wrote REST services and tests."
)


def docx_bytes(text=CV):
    document, out = Document(), io.BytesIO()
    document.add_paragraph(text)
    document.save(out)
    return out.getvalue()


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), False))


def test_redact_removes_contacts_but_keeps_years():
    out = redact(CV)
    for secret in ("sam@example.com", "123-4567", "linkedin.com/in/sam"):
        assert secret not in out
    assert "2019 - 2023" in out


def test_keywords_do_not_match_inside_other_words():
    skills = keywords.parse("JavaScript and going places").skills
    assert "javascript" in skills
    assert "java" not in skills and "go" not in skills


def test_short_or_wrong_files_are_rejected():
    with pytest.raises(CVError):
        extract_text("cv.docx", docx_bytes("hi"))
    with pytest.raises(CVError):
        extract_text("cv.txt", CV.encode())
    with pytest.raises(CVError):
        extract_text("cv.pdf", b"not a pdf")


def test_upload_without_ai_then_edit(client):
    response = client.post("/api/profile/upload", files={"file": ("cv.docx", docx_bytes())})
    assert response.status_code == 200
    body = response.json()
    assert body["method"] == "keywords"
    assert body["roles"][0]["title"] == "Backend Developer"
    body["skills"].append("kafka")
    client.put("/api/profile", json=body)
    assert "kafka" in client.get("/api/profile").json()["profile"]["skills"]


def test_ai_gets_redacted_text(client, monkeypatch):
    seen = {}

    def fake(text):
        seen["text"] = text
        return keywords.parse(text)

    monkeypatch.setattr(claude, "parse", fake)
    client.post("/api/profile/upload", files={"file": ("cv.docx", docx_bytes())}, data={"use_ai": "true"})
    assert "sam@example.com" not in seen["text"]


def test_claude_refusal_is_reported():
    response = SimpleNamespace(stop_reason="refusal", parsed_output=None)
    fake = SimpleNamespace(generate=lambda *_, **__: SimpleNamespace(content=[], stop_reason="refusal"))
    with pytest.raises(claude.AIError):
        claude.parse("text", client=fake)


def test_other_websites_cannot_write(client):
    response = client.post(
        "/api/profile/upload",
        files={"file": ("cv.docx", docx_bytes())},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 403

from fastapi.testclient import TestClient

from app import notify, review
from app.apply import api as apply_api
from app.assistant.tools import Toolbox
from app.db import Email, Job, make_session_factory, utcnow
from app.main import create_app
from app.profile import claude


def _client(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    return sessions, TestClient(create_app(sessions, with_scheduler=False))


def test_documents_are_uploaded_searched_and_deleted(tmp_path):
    sessions, c = _client(tmp_path)
    text = "Lease agreement. The tenancy ends on 30 June 2027 and renewal needs 60 days notice. " * 3 + "Rent is due monthly."
    up = c.post("/api/documents", files={"file": ("lease.txt", text.encode(), "text/plain")})
    assert up.status_code == 201 and up.json()["name"] == "lease.txt"
    hit = c.get("/api/documents/search?q=renew notice").json()
    assert hit[0]["document"] == "lease.txt" and "30 June 2027" in hit[0]["passage"]
    assert c.get("/api/documents/search?q=passport").json() == []
    assert Toolbox(sessions).run("search_documents", {"query": "when does tenancy end"})[0]["document"] == "lease.txt"
    assert c.post("/api/documents", files={"file": ("x.exe", b"abc", "application/octet-stream")}).status_code == 400
    c.delete(f"/api/documents/{up.json()['id']}")
    assert c.get("/api/documents").json() == []


def test_review_counts_the_period(tmp_path):
    sessions, c = _client(tmp_path)
    c.post("/api/money", json={"kind": "income", "amount": 200, "who": "Acme"})
    c.post("/api/tasks", json={"title": "x", "due": "2000-01-01"})
    with sessions() as s:
        s.add(Job(key="1", site="indeed", title="Dev", company="A", location="", url="u", description="", job_type="",
                  is_remote=True, currency="", visa="unknown", date_posted="", status="applied"))
        s.commit()
    text = c.get("/api/review?days=7").json()["text"]
    assert "1 new job found" in text and "1 applied" in text and "1 due or overdue" in text
    assert "earned 200.00" in text
    assert Toolbox(sessions).run("review", {"days": 1}).startswith("Review of today")


def test_urgent_mail_and_lead_are_pushed_once(tmp_path, monkeypatch):
    sessions, c = _client(tmp_path)
    with sessions() as s:
        s.add(Email(gmail_id="g", thread_id="t", message_id="m", sender="hr@acme.com", subject="Interview Tuesday",
                    body="", received_at=utcnow(), category="interview", summary="Invite for Tuesday 10am"))
        s.commit()
    c.post("/api/leads", json={"client": "Beta", "follow_up": "2000-01-01", "stage": "proposal"})
    sent = []
    monkeypatch.setattr(notify, "configured", lambda: True)
    monkeypatch.setattr(notify, "send", sent.append)
    assert review.push_urgent(sessions) == 2
    assert review.push_urgent(sessions) == 0
    assert "Interview email: Interview Tuesday" in sent[0] and "follow up with Beta" in sent[1]


def test_tailored_cv_is_saved_with_the_gaps(tmp_path, monkeypatch):
    sessions, c = _client(tmp_path)
    with sessions() as s:
        s.add(Job(id=1, key="1", site="x", title="Python Dev", company="Acme", location="", url="u", description="Needs Python and Go",
                  job_type="", is_remote=True, currency="", visa="unknown", date_posted=""))
        from app.db import ProfileRow
        s.add(ProfileRow(id=1, data={"headline": "Dev", "seniority": "mid", "years_experience": 3, "location": "", "skills": ["python"], "past_titles": [], "education": [], "languages": [], "roles": []}))
        s.commit()
    monkeypatch.setattr(claude, "available", lambda: True)
    monkeypatch.setattr(claude, "ask", lambda system, prompt, fmt: fmt(
        summary="Python developer.", highlights=["Built APIs"], skills=["python"], gaps=["Go"]))
    out = c.post("/api/applications/1/cv-write")
    assert out.status_code == 200
    text = out.json()["tailored_cv"]
    assert "Built APIs" in text and "Skills: python" in text and "- Go" in text
    assert c.post("/api/applications/1").json()["tailored_cv"] == text

import base64
import email as email_lib
import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi.testclient import TestClient

from app.assistant.tools import Toolbox
from app.db import Approval, Email, Job, MailAccount, SentMail, make_session_factory
from app.mail import gmail, service
from app.main import create_app
from app.profile import claude

REFRESH = "1//refresh-secret"


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _raw(gmail_id, subject, sender, plain="", markup=""):
    parts = []
    if plain:
        parts.append({"mimeType": "text/plain", "body": {"data": _b64(plain)}})
    if markup:
        parts.append({"mimeType": "text/html", "body": {"data": _b64(markup)}})
    return {
        "id": gmail_id, "threadId": f"t-{gmail_id}", "internalDate": "1765400000000",
        "payload": {"mimeType": "multipart/alternative", "parts": parts, "headers": [
            {"name": "From", "value": sender}, {"name": "Subject", "value": subject},
            {"name": "Date", "value": "Thu, 10 Dec 2026 09:30:00 +0600"},
            {"name": "Message-ID", "value": f"<{gmail_id}@mail.example>"},
        ]},
    }


class FakeGoogle:
    def __init__(self):
        self.inbox = {
            "m1": _raw("m1", "Interview invitation", "Ana HR <ana@acme.example>", plain="Hi,\n\nCan you do a call on Monday 10:00?"),
            "m2": _raw("m2", "Weekly digest", "news@site.example", markup="<p>Top <b>stories</b></p><script>x()</script>"),
        }
        self.sent, self.requests = [], []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url == gmail.TOKEN_URL:
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["authorization_code"]:
                return httpx.Response(200, json={"access_token": "at", "refresh_token": REFRESH, "scope": gmail.SCOPES})
            if form["refresh_token"] != [REFRESH]:
                return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
            return httpx.Response(200, json={"access_token": "at"})
        if url.startswith(gmail.REVOKE_URL):
            return httpx.Response(200)
        assert request.headers["Authorization"] == "Bearer at"
        path = request.url.path.removeprefix("/gmail/v1/users/me")
        if path == "/profile":
            return httpx.Response(200, json={"emailAddress": "me@gmail.example"})
        if path == "/messages" and request.method == "GET":
            return httpx.Response(200, json={"messages": [{"id": i} for i in reversed(self.inbox)]})
        if path == "/messages/send":
            self.sent.append(json.loads(request.content))
            return httpx.Response(200, json={"id": f"sent{len(self.sent)}"})
        return httpx.Response(200, json=self.inbox[path.rsplit("/", 1)[1]])


@pytest.fixture
def google(monkeypatch):
    fake = FakeGoogle()
    real = gmail.Gmail
    monkeypatch.setattr(gmail, "Gmail", lambda http=None: real(httpx.Client(transport=httpx.MockTransport(fake))))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "id.apps.googleusercontent.com")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "GOCSPX-secret")
    monkeypatch.setattr(claude, "available", lambda: True)
    return fake


def _sorter(system, prompt, output_format):
    if output_format is service.Sorted:
        if "Interview invitation" in prompt:
            return service.Sorted(category="interview", summary="Call on Monday 10:00.", company="Acme")
        return service.Sorted(category="other", summary="A newsletter.")
    return service.Reply(body="Monday 10:00 works for me.\n\nRakib")


@pytest.fixture
def app(tmp_path, google, monkeypatch):
    monkeypatch.setattr(claude, "ask", _sorter)
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        session.add(Job(id=7, key="7", site="indeed", title="Python Developer", company="ACME GmbH", location="Berlin",
                        url="", description="", job_type="", is_remote=False, currency="", visa="", date_posted="", status="applied"))
        session.commit()
    return sessions, TestClient(create_app(sessions, with_scheduler=False), base_url="http://127.0.0.1:8000")


def _connect(client) -> None:
    start = client.get("/api/mail/connect", follow_redirects=False)
    query = parse_qs(urlsplit(start.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"] and query["redirect_uri"] == ["http://127.0.0.1:8000/api/mail/callback"]
    assert "gmail.send" in query["scope"][0] and "gmail.modify" not in query["scope"][0]
    done = client.get(f"/api/mail/callback?state={query['state'][0]}&code=abc", follow_redirects=False)
    assert done.headers["location"] == "/#/mail?connect=ok"


def test_sign_in_stores_the_token_encrypted_and_checks_state(app):
    sessions, client = app
    assert client.get("/api/mail/status").json()["address"] is None
    assert client.get("/api/mail/callback?state=forged&code=abc", follow_redirects=False).headers["location"] == "/#/mail?connect=expired"

    _connect(client)

    assert client.get("/api/mail/status").json()["address"] == "me@gmail.example"
    with sessions() as session:
        stored = session.get(MailAccount, 1).token
    assert REFRESH not in stored and REFRESH not in base64.b64decode(stored).decode("latin-1")

    client.post("/api/mail/disconnect")
    assert client.get("/api/mail/status").json()["address"] is None


def test_sync_sorts_mail_and_an_interview_moves_the_applied_job(app, google):
    sessions, client = app
    _connect(client)

    assert client.post("/api/mail/sync").json() == {"added": 2, "problems": []}
    assert client.post("/api/mail/sync").json()["added"] == 0  # already known

    listed = client.get("/api/mail").json()
    assert sorted(e["category"] for e in listed) == ["interview", "other"]
    interview = next(e for e in listed if e["category"] == "interview")
    assert interview["summary"] == "Call on Monday 10:00." and interview["job_id"] == 7 and "body" not in interview
    with sessions() as session:
        assert session.get(Job, 7).status == "interview"
        digest = session.query(Email).filter_by(gmail_id="m2").one()
        assert digest.body == "Top stories" and "x()" not in digest.body
    assert client.get("/api/mail?category=interview").json()[0]["id"] == interview["id"]
    assert client.get(f"/api/mail/{interview['id']}").json()["body"].startswith("Hi,")


def test_a_reply_is_sent_only_after_approval_and_as_edited(app, google):
    sessions, client = app
    _connect(client)
    client.post("/api/mail/sync")
    interview = client.get("/api/mail?category=interview").json()[0]

    held = client.post(f"/api/mail/{interview['id']}/draft", json={"instructions": "say Monday works"}).json()
    assert held["kind"] == "send_email" and held["data"]["to"] == "ana@acme.example"
    assert held["data"]["subject"] == "Re: Interview invitation" and google.sent == []

    # paused: nothing goes out and it stays waiting
    client.put("/api/settings", json={"outgoing_paused": True})
    assert client.post(f"/api/approvals/{held['id']}", json={"decision": "approve"}).status_code == 409
    client.put("/api/settings", json={"outgoing_paused": False})
    assert google.sent == [] and len(client.get("/api/approvals").json()) == 1

    gap = client.post(f"/api/approvals/{held['id']}", json={"decision": "approve", "body": "Yes. My notice is [fill in: notice period]."})
    assert gap.status_code == 400 and google.sent == []

    sent = client.post(f"/api/approvals/{held['id']}", json={"decision": "approve", "body": "Monday 10:00 is fine.\n\nRakib"})
    assert sent.status_code == 200 and sent.json()["data"]["body"] == "Monday 10:00 is fine.\n\nRakib"
    [payload] = google.sent
    message = email_lib.message_from_bytes(base64.urlsafe_b64decode(payload["raw"]))
    assert message["To"] == "ana@acme.example" and message["In-Reply-To"] == "<m1@mail.example>"
    assert "Monday 10:00 is fine." in message.get_payload(decode=True).decode() and payload["threadId"] == "t-m1"

    assert client.post(f"/api/approvals/{held['id']}", json={"decision": "approve"}).status_code == 404  # no second send
    [logged] = client.get("/api/mail/sent").json()
    assert logged["to"] == "ana@acme.example" and logged["gmail_id"] == "sent1"
    assert client.get(f"/api/mail/{interview['id']}").json()["status"] == "done"


def test_rejecting_a_draft_sends_nothing(app, google):
    sessions, client = app
    _connect(client)
    client.post("/api/mail/sync")
    interview = client.get("/api/mail?category=interview").json()[0]
    held = client.post(f"/api/mail/{interview['id']}/draft", json={}).json()
    assert client.post(f"/api/approvals/{held['id']}", json={"decision": "reject"}).status_code == 200
    assert google.sent == [] and client.get("/api/mail/sent").json() == []


def test_the_assistant_drafts_but_never_sends(app, google):
    sessions, client = app
    _connect(client)
    client.post("/api/mail/sync")
    tools = Toolbox(sessions)
    [found] = tools.run("find_emails", {"category": "interview"})
    result = tools.run("draft_reply", {"email_id": found["id"]})
    assert "NOT sent" in result["status"] and google.sent == []
    with sessions() as session:
        assert session.query(Approval).filter_by(kind="send_email", status="pending").count() == 1
        assert session.query(SentMail).count() == 0
    assert tools.done == ["Drafted a reply to “Interview invitation”, waiting for your approval"]


def test_a_revoked_token_is_explained(app, google):
    sessions, client = app
    _connect(client)
    with sessions() as session:
        session.get(MailAccount, 1).token = service.secret.protect("revoked")
        session.commit()
    response = client.post("/api/mail/sync")
    assert response.status_code == 502 and "connecting again" in response.json()["detail"]
    assert "revoked" not in response.json()["detail"].replace("expired or revoked", "")


def test_mail_appears_in_the_morning_summary(app, google):
    sessions, client = app
    _connect(client)
    client.post("/api/mail/sync")
    with sessions() as session:
        for email in session.query(Email):
            email.received_at = service.utcnow()
        session.commit()
        from app import personal
        assert "New email: 1 about interviews." in personal.compose(session)


def test_a_whatsapp_reply_is_drafted_for_the_user_to_send(app, google, monkeypatch):
    sessions, client = app
    seen = {}

    def ask(system, prompt, output_format):
        seen["system"], seen["prompt"] = system, prompt
        return service.Reply(body="  Hi! Yes, I can start next week.  ")

    monkeypatch.setattr(claude, "ask", ask)
    response = client.post("/api/mail/chat-draft", json={"message": "Can you build our site?", "instructions": "say yes"})
    assert response.json() == {"reply": "Hi! Yes, I can start next week."}
    assert "WhatsApp" in seen["system"] and "<message>\nCan you build our site?\n</message>" in seen["prompt"]
    assert "say yes" in seen["prompt"] and google.sent == []
    assert client.post("/api/mail/chat-draft", json={"message": ""}).status_code == 422

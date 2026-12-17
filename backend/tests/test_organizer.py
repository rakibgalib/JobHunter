from datetime import datetime

from fastapi.testclient import TestClient

from app import notify, organizer
from app.assistant.tools import Toolbox
from app.db import make_session_factory
from app.main import create_app


def _client(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    return sessions, TestClient(create_app(sessions, with_scheduler=False))


def test_tasks_sort_by_due_flag_overdue_and_finish(tmp_path):
    _, c = _client(tmp_path)
    c.post("/api/tasks", json={"title": "later", "due": "2999-01-01"})
    c.post("/api/tasks", json={"title": "old", "due": "2000-01-01T10:00"})
    c.post("/api/tasks", json={"title": "someday"})
    tasks = c.get("/api/tasks").json()
    assert [t["title"] for t in tasks] == ["old", "later", "someday"]
    assert [t["overdue"] for t in tasks] == [True, False, False]
    assert c.patch(f"/api/tasks/{tasks[0]['id']}", json={"done": True}).json()["done"] is True
    assert len(c.get("/api/tasks").json()) == 2 and len(c.get("/api/tasks?done=true").json()) == 3
    assert c.post("/api/tasks", json={"title": "x", "due": "tomorrow"}).status_code == 422
    assert c.patch("/api/tasks/999", json={"done": True}).status_code == 404


def test_reminder_is_sent_once_and_only_when_due(tmp_path, monkeypatch):
    sessions, c = _client(tmp_path)
    c.post("/api/tasks", json={"title": "call Sam", "due": "2026-12-20T15:00"})
    sent = []
    monkeypatch.setattr(notify, "configured", lambda: True)
    monkeypatch.setattr(notify, "send", sent.append)
    assert organizer.remind_due(sessions, datetime(2026, 12, 20, 14, 0)) == 0
    assert organizer.remind_due(sessions, datetime(2026, 12, 20, 15, 1)) == 1
    assert organizer.remind_due(sessions, datetime(2026, 12, 20, 16, 0)) == 0
    assert sent == ["Reminder: call Sam"]


def test_leads_follow_up_and_stage(tmp_path):
    _, c = _client(tmp_path)
    lead = c.post("/api/leads", json={"client": "Acme", "stage": "proposal", "follow_up": "2000-01-01", "value": 500}).json()
    assert c.get("/api/leads").json()[0]["follow_up_due"] is True
    assert c.patch(f"/api/leads/{lead['id']}", json={"stage": "won"}).json()["stage"] == "won"
    assert c.get("/api/leads").json()[0]["follow_up_due"] is False  # won leads need no chasing
    assert c.post("/api/leads", json={"client": "X", "stage": "dreaming"}).status_code == 422


def test_money_totals_stay_per_currency_and_invoice_lists_income(tmp_path):
    _, c = _client(tmp_path)
    today = organizer.today()
    for body in ({"kind": "income", "amount": 100, "who": "Acme", "note": "Logo"},
                 {"kind": "income", "amount": 50, "who": "acme", "currency": "EUR"},
                 {"kind": "expense", "amount": 30, "who": "Hosting"}):
        assert c.post("/api/money", json=body).status_code == 201
    totals = c.get("/api/money").json()["summary"]["by_currency"]
    assert totals["USD"] == {"income": 100.0, "expense": 30.0, "net": 70.0}
    assert totals["EUR"]["income"] == 50.0
    text = c.get("/api/invoice?client=Acme").json()["text"]
    assert "Logo" in text and "Total: 100.00 USD" in text and today in text
    assert c.get("/api/invoice?client=Nobody").status_code == 404
    assert c.post("/api/money", json={"kind": "income", "amount": -5}).status_code == 422


def test_summary_mentions_due_tasks_and_leads(tmp_path):
    sessions, c = _client(tmp_path)
    c.post("/api/tasks", json={"title": "Renew passport", "due": "2000-01-01"})
    c.post("/api/leads", json={"client": "Acme", "follow_up": "2000-01-01"})
    text = c.get("/api/briefing").json()["text"]
    assert "Renew passport" in text and "follow up with: Acme" in text


def test_assistant_tools_manage_tasks_and_money(tmp_path):
    sessions, c = _client(tmp_path)
    tools = Toolbox(sessions)
    task_id = tools.run("add_task", {"title": "Pay rent", "due": "2026-12-31"})["task_id"]
    tools.run("update_task", {"task_id": task_id, "done": True})
    assert tools.run("list_tasks", {}) == []
    tools.run("log_money", {"kind": "expense", "amount": 12.5, "who": "Cafe"})
    assert tools.run("money_summary", {})["by_currency"]["USD"]["expense"] == 12.5
    assert tools.done[0] == "Task added: Pay rent (due 2026-12-31)"


def test_backup_downloads_a_database_copy(tmp_path, monkeypatch):
    monkeypatch.setenv("PORTAL_DB_URL", f"sqlite:///{tmp_path / 't.db'}")
    _, c = _client(tmp_path)
    c.post("/api/tasks", json={"title": "keep me"})
    body = c.get("/api/backup")
    assert body.status_code == 200 and body.content.startswith(b"SQLite format 3")

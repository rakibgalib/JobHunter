from datetime import datetime

from fastapi.testclient import TestClient

from app import config, personal
from app.assistant import agent
from app.assistant.tools import Toolbox
from app.db import make_session_factory
from app.main import create_app

from test_assistant import Fake, _say, _use


def _setup(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    return sessions, TestClient(create_app(sessions, with_scheduler=False))


def test_summary_is_made_once_a_day_after_its_time(tmp_path, monkeypatch):
    sessions, client = _setup(tmp_path)
    sent = []
    monkeypatch.setattr("app.notify.send", sent.append)
    client.put("/api/settings", json={"name": "Sam", "briefing_time": "08:00", "briefing_telegram": True})

    assert personal.deliver_due(sessions, datetime(2026, 1, 5, 7, 59)) is False
    assert personal.deliver_due(sessions, datetime(2026, 1, 5, 11, 0)) is True
    assert personal.deliver_due(sessions, datetime(2026, 1, 5, 12, 0)) is False
    assert len(sent) == 1 and sent[0].startswith("Good morning, Sam.")


def test_keys_are_saved_but_never_returned(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# mine\nPORTAL_AI_MODEL=x\n", encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", env)
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "old")
    _, client = _setup(tmp_path)

    response = client.put("/api/keys", json={"ANTHROPIC_API_KEY": "sk-secret", "TELEGRAM_CHAT_ID": ""})
    assert response.json()["ANTHROPIC_API_KEY"] is True and response.json()["TELEGRAM_CHAT_ID"] is False
    assert "sk-secret" not in response.text + client.get("/api/settings").text
    assert env.read_text(encoding="utf-8") == "# mine\nPORTAL_AI_MODEL=x\nANTHROPIC_API_KEY=sk-secret\n"
    assert client.put("/api/keys", json={"ANTHROPIC_API_KEY": "a\nPORTAL_DB_URL=x"}).status_code == 422

    assert client.put("/api/keys", json={"JOOBLE_KEYS": "MY:abc-1, sg:def_2"}).json()["JOOBLE_KEYS"] is True
    assert "JOOBLE_KEYS=my:abc-1,sg:def_2\n" in env.read_text(encoding="utf-8")
    for bad in ["abc", "my:abc\nPORTAL_DB_URL=x", "malaysia:abc"]:
        assert client.put("/api/keys", json={"JOOBLE_KEYS": bad}).status_code == 422


def test_memory_is_saved_and_told_to_a_new_conversation(tmp_path):
    sessions, client = _setup(tmp_path)
    conversation = agent.Conversation()
    agent.take_turn(conversation, "no on-site jobs", Toolbox(sessions),
                    Fake(_use("remember", fact="No on-site jobs"), _say("Noted.")))
    [item] = client.get("/api/memories").json()

    later = Fake(_say("Hello."))
    agent.take_turn(agent.Conversation(), "hi", Toolbox(sessions), later)
    assert "No on-site jobs" in later.calls[0]["messages"][0]["content"]
    assert "Part-time jobs: not wanted" in later.calls[0]["messages"][0]["content"]

    Toolbox(sessions).run("forget", {"memory_id": item["id"]})
    assert client.get("/api/memories").json() == []

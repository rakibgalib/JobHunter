from fastapi.testclient import TestClient

from app import lock
from app.db import make_session_factory
from app.main import create_app


def _client(tmp_path):
    lock._failures.clear()
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    return TestClient(create_app(sessions, with_scheduler=False))


def test_no_pin_means_open(tmp_path):
    c = _client(tmp_path)
    assert c.get("/api/auth").json() == {"pin_set": False, "unlocked": True}
    assert c.get("/api/tasks").status_code == 200


def test_pin_locks_the_api_until_entered(tmp_path):
    c = _client(tmp_path)
    assert c.put("/api/auth/pin", json={"pin": "4821"}).json() == {"pin_set": True}
    c.post("/api/auth/lock")
    assert c.get("/api/tasks").status_code == 401
    assert c.get("/api/auth").json() == {"pin_set": True, "unlocked": False}
    assert c.post("/api/auth/unlock", json={"pin": "1111"}).status_code == 403
    assert c.post("/api/auth/unlock", json={"pin": "4821"}).status_code == 200
    assert c.get("/api/tasks").status_code == 200


def test_changing_or_removing_needs_the_current_pin_and_guessing_is_limited(tmp_path):
    c = _client(tmp_path)
    c.put("/api/auth/pin", json={"pin": "4821"})
    assert c.put("/api/auth/pin", json={"pin": "", "current": "0000"}).status_code == 403
    assert c.put("/api/auth/pin", json={"pin": "", "current": "4821"}).json() == {"pin_set": False}
    c.put("/api/auth/pin", json={"pin": "4821"})
    c.post("/api/auth/lock")
    for _ in range(4):
        c.post("/api/auth/unlock", json={"pin": "0000"})
    assert c.post("/api/auth/unlock", json={"pin": "4821"}).status_code == 429
    assert c.put("/api/auth/pin", json={"pin": "12"}).status_code == 422

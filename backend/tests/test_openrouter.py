"""A local stand-in for OpenRouter, so the real headers and bodies are checked."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from app import config
from app.assistant import agent
from app.assistant.tools import Toolbox
from app.db import make_session_factory
from app.main import create_app
from app.profile import claude


@pytest.fixture
def router(monkeypatch):
    seen, replies = [], []

    class Handler(BaseHTTPRequestHandler):
        def answer(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self.answer({"data": [
                {"id": "b/paid", "name": "Zed", "pricing": {"prompt": "0.1", "completion": "0.2"}, "supported_parameters": []},
                {"id": "a/free:free", "name": "Ant", "pricing": {"prompt": "0", "completion": "0"}, "supported_parameters": ["tools"]},
            ]})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
            self.answer({"id": "m", "type": "message", "role": "assistant", "model": body["model"],
                         "content": [{"type": "text", "text": replies.pop(0)}], "stop_reason": "end_turn",
                         "usage": {"input_tokens": 1, "output_tokens": 1}})

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(claude, "OPENROUTER", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("PORTAL_AI_MODEL", "maker/model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "claude-key")
    yield seen, replies
    server.shutdown()


def test_a_claude_key_is_never_sent_to_openrouter(tmp_path, router):
    seen, replies = router
    replies.append("Hello.")
    turn = agent.take_turn(agent.Conversation(), "hi", Toolbox(make_session_factory(f"sqlite:///{tmp_path / 't.db'}")))

    assert turn["reply"] == "Hello." and not turn["error"]
    path, headers, body = seen[0]
    assert path == "/v1/messages" and headers["authorization"] == "Bearer router-key"
    assert "x-api-key" not in headers and "claude-key" not in str(headers)
    assert body["model"] == "maker/model" and body["tools"]
    assert not {"fallbacks", "output_config", "cache_control"} & body.keys()


def test_structured_answers_are_read_from_text_or_refused(router):
    _, replies = router
    full = {"headline": "", "seniority": "", "years_experience": None, "location": "", "skills": ["Python"],
            "past_titles": [], "education": [], "languages": [], "roles": []}
    replies += [f"```json\\n{json.dumps(full)}\\n```", "I cannot do that."]
    assert claude.parse("cv").skills == ["Python"]
    with pytest.raises(claude.AIError, match="usable"):
        claude.parse("cv")


def test_the_model_can_be_listed_and_changed(tmp_path, router, monkeypatch):
    env = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", env)
    client = TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), with_scheduler=False))

    listed = client.get("/api/models").json()
    assert [(m["id"], m["free"], m["tools"]) for m in listed["openrouter"]] == [("a/free:free", True, True), ("b/paid", False, False)]
    assert client.put("/api/model", json={"model": "a/free:free"}).json() == {"current": "a/free:free"}
    assert "PORTAL_AI_MODEL=a/free:free" in env.read_text(encoding="utf-8")
    assert client.put("/api/model", json={"model": "x\nANTHROPIC_API_KEY=y"}).status_code == 422

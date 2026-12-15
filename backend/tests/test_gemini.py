"""Google is replaced by a stand-in, so the real request bodies are checked."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.assistant import agent
from app.assistant.tools import Toolbox
from app.db import make_session_factory
from app.main import create_app
from app.profile import claude


@pytest.fixture
def google(monkeypatch):
    seen, replies = [], []

    def request(method, url, **kwargs):
        seen.append((method, url, kwargs["headers"], json.loads(json.dumps(kwargs.get("json")))))
        status, body = replies.pop(0)
        return httpx.Response(status, json=body)

    monkeypatch.setattr(httpx, "request", request)
    monkeypatch.setenv("PORTAL_AI_MODEL", "gemini-test")
    monkeypatch.setenv("GEMINI_API_KEY", "google-key")
    return seen, replies


def said(*parts, finish="STOP"):
    return 200, {"candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": finish}]}


def test_a_tool_call_goes_round_with_its_thought_signature(tmp_path, google):
    seen, replies = google
    call = {"functionCall": {"name": "find_jobs", "args": {}}, "thoughtSignature": "sig"}
    replies += [said(call), said({"text": "thinking", "thought": True}, {"text": "No jobs yet."})]
    turn = agent.take_turn(agent.Conversation(), "any jobs?", Toolbox(make_session_factory(f"sqlite:///{tmp_path / 't.db'}")))

    assert turn["reply"] == "No jobs yet." and not turn["error"]
    method, url, headers, body = seen[0]
    assert url.endswith("/models/gemini-test:generateContent") and headers == {"x-goog-api-key": "google-key"}
    assert body["tools"][0]["functionDeclarations"][0]["parametersJsonSchema"]["type"] == "object"
    assert "$ref" not in json.dumps(body["tools"])
    history = seen[1][3]["contents"]
    assert [m["role"] for m in history] == ["user", "model", "user"]
    assert history[1]["parts"] == [call]
    answer = history[2]["parts"][0]["functionResponse"]
    assert answer["name"] == "find_jobs" and "result" in answer["response"]


def test_structured_answers_and_errors(google):
    _, replies = google
    full = {"headline": "", "seniority": "", "years_experience": None, "location": "", "skills": ["Python"],
            "past_titles": [], "education": [], "languages": [], "roles": []}
    replies += [said({"text": json.dumps(full)}),
                (400, {"error": {"message": "API key not valid. Please pass a valid API key."}}),
                (429, {"error": {"message": "quota"}}),
                said(finish="SAFETY")]
    assert claude.parse("cv").skills == ["Python"]
    for message in ("rejected the API key", "rate limiting", "did not finish"):
        with pytest.raises(claude.AIError, match=message):
            claude.parse("cv")


def test_gemini_models_are_listed_when_a_key_is_saved(tmp_path, google, monkeypatch):
    _, replies = google
    monkeypatch.setattr(claude, "catalogue", lambda: [])
    chat = {"supportedGenerationMethods": ["generateContent"]}
    replies.append((200, {"models": [{"name": "models/gemini-a", "displayName": "Gemini A", **chat},
                                     {"name": "models/gemini-a-tts", **chat},
                                     {"name": "models/gemini-embedding", "supportedGenerationMethods": ["embedContent"]}]}))
    client = TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), with_scheduler=False))
    assert client.get("/api/models").json()["gemini"] == [{"id": "gemini-a", "name": "Gemini A"}]

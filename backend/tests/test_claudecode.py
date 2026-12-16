import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.db import make_session_factory
from app.main import create_app
from app.profile import claude, claudecode
from app.profile.errors import AIError

TOOLS = [{"name": "find_jobs", "description": "Search.", "input_schema": {"type": "object"}}]


def _fake_run(monkeypatch, result, code=0, stderr=""):
    seen = {}

    def run(args, prompt, timeout):
        seen.update(args=args, prompt=prompt)
        return SimpleNamespace(returncode=code, stdout=json.dumps({"result": result}), stderr=stderr)

    monkeypatch.setattr(claudecode, "_run", run)
    return seen


def test_text_answer_and_no_key_or_tools_are_passed(monkeypatch):
    seen = _fake_run(monkeypatch, '{"text": "Hello.", "tool_calls": []}')
    out = claudecode.generate("claude-code:sonnet", "Be brief.", [{"role": "user", "content": "hi"}], 100, 10, tools=TOOLS)
    assert out.stop_reason == "end_turn" and out.content[0].text == "Hello."
    args = seen["args"]
    assert args[args.index("--model") + 1] == "sonnet" and args[args.index("--tools") + 1] == ""
    assert "--no-session-persistence" in args and "USER: hi" in seen["prompt"]


def test_tool_call_is_read_and_unknown_tools_are_dropped(monkeypatch):
    _fake_run(monkeypatch, 'Sure {"text": "", "tool_calls": [{"name": "find_jobs", "input": {"q": "x"}}, {"name": "rm_rf", "input": {}}]}')
    out = claudecode.generate("claude-code:opus", "s", [{"role": "user", "content": "go"}], 100, 10, tools=TOOLS)
    assert out.stop_reason == "tool_use" and [(b.name, b.input) for b in out.content] == [("find_jobs", {"q": "x"})]


def test_plain_words_are_still_an_answer(monkeypatch):
    _fake_run(monkeypatch, "Just words")
    out = claudecode.generate("claude-code:haiku", "s", [{"role": "user", "content": "go"}], 100, 10, tools=TOOLS)
    assert out.content[0].text == "Just words"


def test_not_signed_in_is_explained(monkeypatch):
    _fake_run(monkeypatch, "Not logged in · Please run /login", code=1)
    with pytest.raises(AIError, match="not signed in"):
        claudecode.generate("claude-code:sonnet", "s", [{"role": "user", "content": "x"}], 100, 10)


def test_old_claude_ids_use_claude_code(monkeypatch):
    monkeypatch.setenv("PORTAL_AI_MODEL", "claude-opus-5-5")
    assert claude.model() == "claude-code:sonnet" and claude.code() and claude.provider() == "Claude Code"


def test_sign_in_endpoints(tmp_path, monkeypatch):
    client = TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), with_scheduler=False))
    monkeypatch.setattr(claudecode, "program", lambda: None)
    assert client.get("/api/claude-code").json()["installed"] is False
    assert client.post("/api/claude-code/sign-in").status_code == 400


def test_tool_markup_is_retried_then_refused(monkeypatch):
    replies = iter(['<invoke name="noop"></invoke>', '{"text": "Done.", "tool_calls": []}'])
    monkeypatch.setattr(claudecode, "_run", lambda a, p, t: SimpleNamespace(returncode=0, stdout=json.dumps({"result": next(replies)}), stderr=""))
    out = claudecode.generate("claude-code:sonnet", "s", [{"role": "user", "content": "x"}], 100, 10, tools=TOOLS)
    assert out.content[0].text == "Done."
    monkeypatch.setattr(claudecode, "_run", lambda a, p, t: SimpleNamespace(returncode=0, stdout=json.dumps({"result": "</invoke></invoke>"}), stderr=""))
    with pytest.raises(AIError, match="expected format"):
        claudecode.generate("claude-code:sonnet", "s", [{"role": "user", "content": "x"}], 100, 10, tools=TOOLS)

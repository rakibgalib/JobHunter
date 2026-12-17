from types import SimpleNamespace

import anthropic
from fastapi.testclient import TestClient

from app.assistant import agent
from app.assistant.tools import Toolbox
from app.db import Job, Search, make_session_factory
from app.main import create_app


def _use(tool, /, **arguments):
    return SimpleNamespace(
        stop_reason="tool_use",
        content=[SimpleNamespace(type="tool_use", id=tool, name=tool, input=arguments)],
    )


def _say(text):
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])


class Fake:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def generate(self, model, system, messages, max_tokens, timeout, tools=None, json_only=False):
        return self.create(model=model, system=system, messages=messages, tools=tools)

    def create(self, **request):
        self.calls.append({**request, "messages": list(request["messages"])})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def _sessions(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        session.add(Job(
            id=1, key="1", site="indeed", title="Python Developer", company="Acme", location="Berlin", url="",
            description="", job_type="", is_remote=True, currency="", visa="yes", date_posted="",
        ))
        session.commit()
    return sessions


def test_tools_run_and_history_carries_over(tmp_path):
    sessions = _sessions(tmp_path)
    started, conversation = [], agent.Conversation()
    runner = lambda _s, search_id: started.append(search_id) or True
    client = Fake(
        _use("find_jobs", text="python"),
        _use("set_job_status", job_id=1, status="saved"),
        _use("create_search", name="DE", filters={"search_terms": ["python"], "country": "germany"}),
        _use("run_search", search_id=1),
        _say("Saved it."),
        _say("Yes."),
    )
    turn = agent.take_turn(conversation, "save the python one", Toolbox(sessions, runner), client)

    assert (turn["reply"], turn["error"]) == ("Saved it.", "")
    assert [j["id"] for j in turn["jobs"]] == [1] and started == [1] and len(turn["done"]) == 3
    with sessions() as session:
        assert session.get(Job, 1).status == "saved"
    kept = len(conversation.messages)
    agent.take_turn(conversation, "does it mention visa?", Toolbox(sessions, runner), client)
    assert len(client.calls[-1]["messages"]) == kept + 1  # earlier turn sent again, unchanged


def test_bad_tool_input_is_reported_and_a_failed_turn_is_not_kept(tmp_path):
    sessions, conversation = _sessions(tmp_path), agent.Conversation()
    client = Fake(_use("set_job_status", job_id=99, status="saved"), anthropic.AnthropicError("down"))
    turn = agent.take_turn(conversation, "save it", Toolbox(sessions), client)

    assert "down" in turn["error"] and conversation.messages == []
    assert client.calls[1]["messages"][-1]["content"][0]["is_error"] is True


def test_deleting_waits_for_approval(tmp_path):
    sessions = _sessions(tmp_path)
    with sessions() as session:
        session.add(Search(id=1, name="DE", filters={"search_terms": ["python"]}))
        session.commit()
    Toolbox(sessions).run("delete_search", {"search_id": 1})
    client = TestClient(create_app(sessions, with_scheduler=False))
    [held] = client.get("/api/approvals").json()
    assert len(client.get("/api/searches").json()) == 1

    assert client.post(f"/api/approvals/{held['id']}", json={"decision": "approve"}).status_code == 200
    assert client.get("/api/searches").json() == [] and client.get("/api/approvals").json() == []


def test_without_a_key_the_assistant_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr("app.profile.claude.available", lambda: False)
    client = TestClient(create_app(_sessions(tmp_path), with_scheduler=False))
    assert client.post("/api/assistant", json={"text": "hi"}).status_code == 503


def test_settings_change_only_named_fields_and_report_each(tmp_path):
    sessions = _sessions(tmp_path)
    client = TestClient(create_app(sessions, with_scheduler=False))
    client.put("/api/settings", json={"name": "Rakib", "target_countries": "Malaysia, Singapore"})
    tools = Toolbox(sessions)

    result = tools.run("update_settings", {"target_countries": "Malaysia, Singapore, Japan", "include_parttime": False, "name": "Rakib"})

    saved = client.get("/api/settings").json()["settings"]
    assert saved["target_countries"] == "Malaysia, Singapore, Japan" and saved["include_parttime"] is False
    assert saved["name"] == "Rakib" and saved["briefing_time"] == "08:00"
    assert tools.done == ["Target countries: Malaysia, Singapore → Malaysia, Singapore, Japan", "Part-time jobs: on → off"]
    assert "Saved searches keep" in result["note"]
    assert tools.run("get_settings", {})["target_countries"] == "Malaysia, Singapore, Japan"
    assert tools.run("update_settings", {"name": "Rakib"}).startswith("nothing changed")


def test_bad_settings_are_refused_and_keys_cannot_be_set(tmp_path):
    import pytest
    sessions = _sessions(tmp_path)
    tools = Toolbox(sessions)
    with pytest.raises(ValueError):
        tools.run("update_settings", {"briefing_time": "7:30pm"})
    with pytest.raises(ValueError):
        tools.run("update_settings", {"target_roles": "x" * 301})
    tools.run("update_settings", {"ANTHROPIC_API_KEY": "sk-ant-123", "home_country": "Bangladesh"})  # unknown field ignored
    client = TestClient(create_app(sessions, with_scheduler=False))
    body = client.get("/api/settings").json()
    assert body["settings"]["home_country"] == "Bangladesh" and "ANTHROPIC_API_KEY" not in body["settings"]
    assert tools.done == ["Home country: (empty) → Bangladesh"]


def test_assistant_changes_a_setting_through_a_turn(tmp_path):
    sessions = _sessions(tmp_path)
    client = Fake(_use("update_settings", briefing_time="07:30"), _say("Done, 7:30 from tomorrow."))
    turn = agent.take_turn(agent.Conversation(), "move my summary to 7:30", Toolbox(sessions), client)
    assert not turn["error"] and turn["done"] == ["Morning summary time: 08:00 → 07:30"]
    assert "update_settings" in {t["name"] for t in client.calls[0]["tools"]}

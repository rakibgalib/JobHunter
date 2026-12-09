from datetime import timedelta

from fastapi.testclient import TestClient

from app.db import Job, Run, Search, make_session_factory, utcnow
from app.main import create_app
from app.pipeline import run


def _job(key, status="new", age_hours=0):
    return Job(
        key=key, site="indeed", title=key, company="Acme", location="", url="", description="",
        job_type="", is_remote=False, currency="", visa="unknown", date_posted="", status=status,
        first_seen_at=utcnow() - timedelta(hours=age_hours),
    )


def test_dashboard_counts_new_and_tracked_jobs(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        session.add_all([_job("fresh"), _job("old", age_hours=48), _job("sent", "applied", 48), _job("gone", "hidden")])
        session.commit()
    data = TestClient(create_app(sessions, with_scheduler=False)).get("/api/dashboard").json()

    assert (data["total"], data["new_today"], data["counts"]["applied"]) == (3, 1, 1)
    assert [j["title"] for j in data["top"]] == ["fresh"]


def test_an_interrupted_run_is_not_shown_as_running(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        session.add(Search(id=1, name="x", filters={"search_terms": ["python"]}))
        session.add(Run(search_id=1, messages=[]))  # never finished
        session.commit()
    client = TestClient(create_app(sessions, with_scheduler=False))
    assert client.get("/api/searches").json()[0]["running"] is False

    seen = []
    run.run_search(sessions, 1, fetch=lambda f: (seen.append(1 in run.progress) or [], []))
    assert seen == [True] and 1 not in run.progress

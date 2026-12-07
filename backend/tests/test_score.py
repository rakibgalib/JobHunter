from datetime import date

from fastapi.testclient import TestClient

from app.db import make_session_factory
from app.main import create_app
from app.pipeline.run import run_search
from app.pipeline.score import fit
from app.profile import claude_score
from app.profile.models import Profile

PROFILE = {
    "headline": "", "seniority": "", "years_experience": None, "location": "",
    "skills": ["python", "django", "sql"], "past_titles": [], "education": [], "languages": [],
    "roles": [{"title": "Python Developer", "reason": "", "missing_skills": []}],
}


def row(job_id, title, company, description):
    return {"id": job_id, "site": "indeed", "title": title, "company": company, "location": "",
            "job_url": f"https://example.com/{job_id}", "description": description,
            "date_posted": date.today()}


def test_relevant_job_outranks_one_sharing_only_a_generic_word():
    profile = Profile(**PROFILE)
    good, _ = fit("Senior Python Developer", "Django and SQL", profile)
    bad, _ = fit("Game Developer", "Unity and art", profile)
    assert good >= 70 > 30 > bad


def test_missing_description_is_capped():
    assert fit("Python Developer", "", Profile(**PROFILE))[0] == 70


def test_list_sorts_filters_and_keeps_claude_scores_until_profile_changes(tmp_path, monkeypatch):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    client = TestClient(create_app(sessions, with_scheduler=False))
    search_id = client.post(
        "/api/searches", json={"name": "x", "filters": {"search_terms": ["x"]}}
    ).json()["id"]
    rows = [row("1", "Python Developer", "A", "django sql"), row("2", "Technical Artist", "B", "maya")]
    run_search(sessions, search_id, lambda _f: (rows, []))

    assert client.get("/api/jobs").json()["items"][0]["score"] is None
    assert client.post("/api/jobs/score").status_code == 400

    client.put("/api/profile", json=PROFILE)
    items = client.get("/api/jobs").json()["items"]
    assert [i["company"] for i in items] == ["A", "B"]
    assert client.get("/api/jobs", params={"min_score": 50}).json()["total"] == 1

    artist = items[1]["id"]
    monkeypatch.setattr(claude_score, "rate", lambda _p, jobs: {artist: (95, "great")})
    assert client.post("/api/jobs/score").json() == {"scored": 1}
    top = client.get("/api/jobs").json()["items"][0]
    assert (top["id"], top["scored_by"]) == (artist, "claude")

    client.put("/api/profile", json=PROFILE | {"skills": ["python"]})
    assert all(i["scored_by"] == "keywords" for i in client.get("/api/jobs").json()["items"])

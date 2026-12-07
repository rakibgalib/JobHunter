from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.db import make_session_factory
from app.main import create_app
from app.pipeline.filters import passes
from app.pipeline.normalize import normalize, visa_flag
from app.pipeline.run import run_search
from app.schemas import Filters
from app.sources import jobspy_source

NAN = float("nan")


def row(**changes):
    base = {
        "id": "1", "site": "indeed", "title": "Python Developer", "company": "Acme",
        "location": "Remote, USA", "job_url": "https://example.com/1", "description": "Django work",
        "job_type": "fulltime", "is_remote": False, "interval": "hourly", "min_amount": 40.0,
        "max_amount": 50.0, "currency": "USD", "date_posted": date.today(),
    }
    return base | changes


def filters(**changes):
    return Filters(**({"search_terms": ["python"]} | changes))


def test_normalize_annualises_pay_and_detects_remote_from_location():
    job = normalize(row())
    assert job["salary_max"] == 104000
    assert job["is_remote"] is True


def test_normalize_treats_nan_as_missing():
    job = normalize(row(location=NAN, job_type=NAN, min_amount=NAN, max_amount=NAN, interval=NAN))
    assert (job["location"], job["job_type"], job["salary_min"]) == ("", "", None)


@pytest.mark.parametrize("text, expected", [
    ("We offer visa sponsorship", "yes"),
    ("We are unable to offer visa sponsorship", "no"),
    ("We do not sponsor visas", "no"),
    ("Great team", "unknown"),
])
def test_visa_flag(text, expected):
    assert visa_flag(text) == expected


@pytest.mark.parametrize("changes, expected", [
    ({}, True),
    ({"exclude_keywords": ["django"]}, False),
    ({"include_keywords": ["java"]}, False),
    ({"exclude_companies": ["ACME"]}, False),
    ({"job_types": ["parttime"]}, False),
    ({"min_salary": 200000}, False),
    ({"min_salary": 200000, "salary_currency": "EUR"}, True),
    ({"visa_only": True}, False),
])
def test_filters(changes, expected):
    assert passes(normalize(row()), filters(**changes)) is expected


def test_old_jobs_are_dropped():
    assert not passes(normalize(row(date_posted=date(2020, 1, 1))), filters())


def test_source_isolates_failures_and_skips_wrong_country():
    def scrape(site_name, **_):
        if site_name == "linkedin":
            raise RuntimeError("blocked")
        return pd.DataFrame([row()])

    rows, messages = jobspy_source.search(
        filters(sites=["linkedin", "indeed", "bdjobs"]), scrape=scrape, pause=lambda _: None
    )
    assert len(rows) == 1
    assert any("blocked" in m for m in messages)
    assert any(m.startswith("bdjobs: skipped") for m in messages)


def test_run_stores_once_and_api_lists_it(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    client = TestClient(create_app(sessions, with_scheduler=False))
    created = client.post("/api/searches", json={"name": "py", "filters": {"search_terms": ["python"]}})
    search_id = created.json()["id"]
    cross_post = row(id="2", site="linkedin")
    fetch = lambda _f: ([row(), cross_post], [])

    run_search(sessions, search_id, fetch)
    run_search(sessions, search_id, fetch)

    body = client.get("/api/jobs", params={"search_id": search_id}).json()
    assert body["total"] == 1
    assert client.get("/api/searches").json()[0]["last_run"]["added"] == 0
    job_id = body["items"][0]["id"]
    client.patch(f"/api/jobs/{job_id}", json={"status": "hidden"})
    assert client.get("/api/jobs").json()["total"] == 0
    assert client.delete(f"/api/searches/{search_id}").status_code == 204


def test_blank_search_term_is_rejected(tmp_path):
    client = TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), False))
    response = client.post("/api/searches", json={"name": "x", "filters": {"search_terms": ["  "]}})
    assert response.status_code == 422

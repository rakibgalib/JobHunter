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
    ("Applicants who do not require OKX's sponsorship of a visa", "no"),
    ("Great team", "unknown"),
    ("The company will apply for your Employment Pass", "yes"),
    ("We help you with the work permit and visa process", "yes"),
    ("Work permit support and relocation provided", "yes"),
    ("Foreigners are welcome to apply", "yes"),
    ("We support your Blue Card application", "yes"),
    ("We are a recognised sponsor for highly skilled migrants", "yes"),
    ("You must apply for your own visa", "unknown"),
    ("Visa sponsorship is not available.", "no"),
    ("Malaysian Citizens Only", "no"),
    ("Malaysians only", "no"),
    ("Open to Singaporeans only", "no"),
    ("You must be a Canadian citizen or permanent resident", "no"),
    ("Candidates must have the right to work in the UK", "no"),
    ("Visa holders welcome, but we provide no visa help", "no"),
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
    ({"visa": "sponsors"}, False),
    ({"visa": "open"}, True),
])
def test_filters(changes, expected):
    assert passes(normalize(row()), filters(**changes)) is expected


@pytest.mark.parametrize("text, visa, expected", [
    ("Malaysians only", "open", False),
    ("Malaysians only", "any", True),
    ("We will apply for your Employment Pass", "sponsors", True),
])
def test_visa_modes(text, visa, expected):
    assert passes(normalize(row(description=text)), filters(visa=visa)) is expected


@pytest.mark.parametrize("job_type, search_types, include, expected", [
    ("parttime", [], False, False),
    ("parttime", [], True, True),
    ("parttime", ["parttime"], False, True),  # the search asks for it itself
    ("fulltime,parttime", [], False, True),
    ("", [], False, True),  # type not stated
])
def test_parttime_switch(job_type, search_types, include, expected):
    job = normalize(row(job_type=job_type))
    assert passes(job, filters(job_types=search_types), include_parttime=include) is expected


def test_run_keeps_parttime_unless_settings_leave_it_out(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    client = TestClient(create_app(sessions, with_scheduler=False))
    search_id = client.post("/api/searches", json={"name": "py", "filters": {"search_terms": ["python"]}}).json()["id"]
    fetch = lambda _f: ([row(), row(id="2", job_url="https://example.com/2", title="Tutor", job_type="parttime")], [])

    run_search(sessions, search_id, fetch)
    assert client.get("/api/jobs").json()["total"] == 2

    settings = client.get("/api/settings").json()["settings"]
    assert client.put("/api/settings", json=settings | {"include_parttime": False}).status_code == 200
    other = client.post("/api/searches", json={"name": "py2", "filters": {"search_terms": ["rust"]}}).json()["id"]
    run_search(sessions, other, lambda _f: ([row(id="3", job_url="https://example.com/3", title="Tutor 2", job_type="parttime")], []))
    assert client.get("/api/jobs").json()["total"] == 2


def test_searches_saved_before_the_visa_choice_still_load():
    assert Filters(**{"search_terms": ["x"], "visa_only": True}).visa == "sponsors"
    assert Filters(**{"search_terms": ["x"], "visa_only": False}).visa == "any"


CARD = """<li class="job-slot"><div class="job-card"><div class="job-card__info">
<p class="job-card__fact"><svg><path d="M1"/></svg>
        {country}
      </p><p class="job-card__fact"><svg></svg> HENNGE </p></div>
<div class="job-card__title"><a href="{link}" class="block"><b>Engineer</b> in Tokyo</a></div></div></li>"""
POSTING = """<script type="application/ld+json">{"@type": "BreadcrumbList"}</script>
<script type="application/ld+json">{"@type": "JobPosting", "title": "Senior Software Engineer (Backend &amp; Infra)",
"description": "<p>Build things. We do not sponsor visas.</p>", "datePosted": "2026-12-01", "employmentType": "FULL_TIME",
"hiringOrganization": {"@type": "Organization", "name": "HENNGE"},
"jobLocation": {"@type": "Place", "address": {"addressLocality": "Tokyo", "addressCountry": "Japan"}}}</script>"""


def test_relocate_me_reads_cards_then_job_pages_in_the_wanted_country():
    pages = {
        "https://relocate.me/international-jobs/backend-developer":
            CARD.format(country="Japan", link="/japan/tokyo/hennge/senior-engineer-10241")
            + CARD.format(country="Spain", link="/spain/barcelona/x/dev-10300"),
        "https://relocate.me/japan/tokyo/hennge/senior-engineer-10241": POSTING,
    }
    asked = []

    def get(url):
        asked.append(url)
        return pages.get(url, "")

    rows, messages = jobspy_source.search(
        filters(search_terms=["Backend Developer"], country="japan", sites=["relocate_me"]), pause=lambda _: None, fetch=get
    )
    assert messages == [] and len(rows) == 1
    assert not any("barcelona" in url for url in asked)  # other countries cost no request
    job = normalize(rows[0])
    assert (job["title"], job["company"], job["location"], job["job_type"], job["date_posted"]) == (
        "Senior Software Engineer (Backend & Infra)", "HENNGE", "Tokyo, Japan", "fulltime", "2026-12-01")
    assert job["visa"] == "no"  # the advert's own refusal wins over the board's promise
    assert normalize(dict(rows[0], description="Build things.\n\n" + rows[0]["description"].split("\n\n")[-1]))["visa"] == "yes"


def test_jooble_uses_the_key_for_that_country(monkeypatch):
    monkeypatch.setenv("JOOBLE_KEYS", "my:KEYMY,sg:KEYSG")
    sent = []

    def post(url, body):
        sent.append((url, body))
        return {"totalCount": 1, "jobs": [{
            "id": 7, "title": "<b>Backend</b> Developer", "company": "Snappymob", "location": "Kuala Lumpur",
            "snippet": "Employer-Sponsored Work Visa: full visa sponsorship&nbsp;", "type": "Full-time",
            "link": "https://my.jooble.org/desc/7", "updated": "2026-12-09T10:00:00.000"}]}

    rows, messages = jobspy_source.search(
        filters(country="malaysia", sites=["jooble"], visa="sponsors"), pause=lambda _: None, fetch=post
    )
    assert sent[0][0] == "https://my.jooble.org/api/KEYMY"
    assert sent[0][1]["location"] == "malaysia"
    job = normalize(rows[0])
    assert (job["title"], job["job_type"], job["visa"], job["date_posted"]) == (
        "Backend Developer", "fulltime", "yes", "2026-12-09")
    assert messages == []


def test_jooble_without_a_key_for_the_country_says_so(monkeypatch):
    monkeypatch.setenv("JOOBLE_KEYS", "my:KEYMY")
    rows, messages = jobspy_source.search(
        filters(country="germany", sites=["jooble"]), pause=lambda _: None, fetch=lambda *_: {}
    )
    assert rows == [] and "de.jooble.org" in messages[0]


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


def test_site_that_answers_429_is_left_alone_and_proxies_are_passed(monkeypatch):
    monkeypatch.setattr(jobspy_source, "_blocked", {})
    monkeypatch.setenv("JOBSPY_PROXIES", "u:p@h1:80, h2:80")
    seen = []

    def scrape(site_name, **kw):
        seen.append(kw["proxies"])
        raise RuntimeError("response status code 429 (blocked: use a proxy)")

    f = filters(sites=["linkedin"])
    jobspy_source.search(f, scrape=scrape, pause=lambda _: None)
    _, messages = jobspy_source.search(f, scrape=scrape, pause=lambda _: None)
    assert seen == [["u:p@h1:80", "h2:80"]]  # the second search never asked
    assert "skipped, blocked it with 429" in messages[0]


def test_country_jobspy_does_not_know_still_searches_sites_that_cover_it():
    calls = {}

    def scrape(site_name, **kw):
        calls[site_name] = kw
        return pd.DataFrame([row(site=site_name)])

    rows, messages = jobspy_source.search(
        filters(country="Bangladesh", sites=["indeed", "bdjobs", "linkedin"]), scrape=scrape, pause=lambda _: None
    )
    assert set(calls) == {"bdjobs", "linkedin"}
    assert calls["linkedin"]["location"] == "Bangladesh"
    assert any(m.startswith("indeed: skipped") for m in messages)
    assert len(rows) == 2


def test_advert_text_is_fetched_only_when_a_filter_reads_it():
    calls = {}

    def scrape(site_name, **kw):
        calls[site_name] = kw["fetch_description"]
        return pd.DataFrame([row(site=site_name)])

    jobspy_source.search(filters(sites=["indeed", "linkedin"]), scrape=scrape, pause=lambda _: None)
    assert calls == {"indeed": False, "linkedin": False}
    jobspy_source.search(filters(sites=["indeed", "linkedin"], visa="open"), scrape=scrape, pause=lambda _: None)
    assert calls == {"indeed": False, "linkedin": True}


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


def test_remote_boards_give_remote_rows_that_keep_their_source_and_link():
    def get(url):
        if "remotive" in url:
            return {"jobs": [{"id": 5, "title": "Python Dev", "company_name": "Acme", "job_type": "freelance",
                              "url": "https://remotive.com/j/5", "candidate_required_location": "Worldwide",
                              "publication_date": "2026-12-15T10:00:00", "description": "<p>Hi</p>"}]}
        return [{"legal": "terms"},
                {"id": "9", "position": "Senior Python Engineer", "company": "Beta", "tags": ["python"],
                 "url": "https://remoteok.com/9", "date": "2026-12-16T00:00:00+00:00", "salary_min": 80000, "salary_max": 100000},
                {"id": "10", "position": "Chef", "company": "Gamma", "tags": [], "url": "https://remoteok.com/10"}]

    rows, messages = jobspy_source.search(
        filters(search_terms=["python"], sites=["remotive", "remoteok"]), pause=lambda _: None, fetch=get)
    jobs = {r["site"]: normalize(r) for r in rows}
    assert messages == [] and len(rows) == 2  # the chef does not match
    assert jobs["remotive"]["job_type"] == "contract" and jobs["remotive"]["is_remote"]
    assert jobs["remotive"]["url"] == "https://remotive.com/j/5" and jobs["remotive"]["date_posted"] == "2026-12-15"
    assert jobs["remoteok"]["salary_min"] == 80000 and jobs["remoteok"]["site"] == "remoteok"

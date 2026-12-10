import io
import json
import tarfile

import pytest
from fastapi.testclient import TestClient

from app.companies import boards, directory
from app.db import make_session_factory
from app.main import create_app

PROFILE = {
    "headline": "", "seniority": "", "years_experience": None, "location": "", "skills": ["python"],
    "past_titles": [], "education": [], "languages": [],
    "roles": [{"title": "Python Developer", "reason": "", "missing_skills": []}],
}


def archive():
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for slug, text in {
            "acme": "---\ntitle: Acme\ncareers_url: https://jobs.lever.co/acme\ntechnologies: [python]\n---\nbody",
            "zed": "---\ntitle: Zed\nregion: europe\n---\n",
            "broken": "---\ntitle: [\n---\n",
        }.items():
            data = text.encode()
            info = tarfile.TarInfo(f"repo/src/companies/{slug}.md")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


# the shape of the real README, rows copied from it
README = """# 📝 Resume preparation
| Not | a | https://company.example |
# 🏢 Companies hiring internationally
| Company name | Location(s) | Careers page |
|-------|--------------|---------------|
| BandLab | Singapore 🇸🇬 | https://www.bandlab.com/careers |
| Byborg Enterprises | Luxembourg 🇱🇺 <br> Budapest 🇭🇺| https://careers.smartrecruiters.com/DoclerHolding |
# 🗣 Job interviews
""".encode()


def test_relocation_list_reads_only_the_companies_table():
    companies = directory.parse_relocation(README.decode())
    assert [c["slug"] for c in companies] == ["relocate-bandlab", "relocate-byborg-enterprises"]
    assert companies[1]["remote_policy"].endswith("Luxembourg 🇱🇺, Budapest 🇭🇺")
    assert companies[0]["careers_url"] == "https://www.bandlab.com/careers"


@pytest.mark.parametrize("text, expected", [
    ("https://boards.greenhouse.io/circleci/jobs/1", "greenhouse:circleci"),
    ('<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme"></script>', "greenhouse:acme"),
    ('<a href="https://jobs.ashbyhq.com/Deel">', "ashby:Deel"),
    ("https://example.com/careers", ""),
])
def test_find_board(text, expected):
    assert boards.find_board(text) == expected


@pytest.mark.parametrize("url", ["http://127.0.0.1/admin", "http://localhost:8000", "file:///etc/passwd"])
def test_careers_links_cannot_reach_private_addresses(url):
    with pytest.raises(ValueError):
        boards.discover(url)


def test_greenhouse_html_becomes_text():
    payload = {"jobs": [{"id": 1, "title": "Dev", "absolute_url": "https://x", "content": "&lt;p&gt;Python &amp;amp; SQL&lt;/p&gt;"}]}
    rows = boards.openings("greenhouse:acme", "Acme", get=lambda *_: ("", json.dumps(payload)))
    assert rows[0]["description"] == "Python & SQL"


def test_sync_rank_and_check_stores_only_relevant_openings(tmp_path, monkeypatch):
    client = TestClient(create_app(make_session_factory(f"sqlite:///{tmp_path / 't.db'}"), False))
    monkeypatch.setattr(directory, "download", lambda url=directory.ARCHIVE: archive() if url == directory.ARCHIVE else README)
    assert client.post("/api/companies/sync").json() == {"companies": 4}
    relocating = client.get("/api/companies", params={"region": "relocation"}).json()
    assert [c["title"] for c in relocating["items"]] == ["BandLab", "Byborg Enterprises"]
    client.put("/api/profile", json=PROFILE)
    assert client.get("/api/companies").json()["items"][0]["matched"] == ["python"]

    rows = [
        boards._row("lever", n, title, "Acme", "Remote", f"https://x/{n}", text, True, "")
        for n, title, text in [(1, "Python Developer", "python"), (2, "Sales Director", "quota")]
    ]
    monkeypatch.setattr(boards, "openings", lambda *_: rows)
    client.patch("/api/companies/acme", json={"following": True})
    client.post("/api/companies/acme/check")
    client.post("/api/companies/sync")  # syncing again keeps your choices

    company = client.get("/api/companies", params={"following": True}).json()["items"][0]
    assert company["board"] == "lever:acme"
    assert company["result"] == "2 openings, 1 match your profile, 1 new in Jobs."
    assert [j["title"] for j in client.get("/api/jobs").json()["items"]] == ["Python Developer"]

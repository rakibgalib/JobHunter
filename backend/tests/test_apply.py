import pytest
from fastapi.testclient import TestClient

from app.apply import filler, routes
from app.db import Job, make_session_factory
from app.main import create_app


def test_only_known_https_boards_get_your_details():
    assert routes.form_url("https://jobs.lever.co/acme/123") == "https://jobs.lever.co/acme/123/apply"
    assert routes.form_url("https://jobs.ashbyhq.com/acme/9/application").endswith("/9/application")
    assert routes.form_url("https://boards.greenhouse.io/acme/jobs/1?gh_jid=1").endswith("jobs/1?gh_jid=1")
    for url in ("http://jobs.lever.co/acme/1", "https://jobs.lever.co.evil.com/a", "https://x@jobs.lever.co/a",
                "https://www.linkedin.com/jobs/1", "javascript:alert(1)", ""):
        assert routes.form_url(url) == ""


def test_email_route_only_when_the_advert_asks():
    assert routes.apply_email("About us\nSend your CV to jobs@acme.com.") == "jobs@acme.com"
    assert routes.apply_email("Questions? hello@acme.com") == ""
    assert routes.apply_email("To apply with adjustments: accommodations@acme.com") == ""


def test_submitting_is_logged_and_moves_the_job(tmp_path, monkeypatch):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        session.add(Job(
            id=1, key="1", site="lever", title="Dev", company="Acme", location="", url="https://jobs.lever.co/a/1",
            description="", job_type="", is_remote=False, currency="", visa="unknown", date_posted="",
        ))
        session.commit()
    seen = []
    monkeypatch.setattr(filler, "open_and_fill", lambda url, details, cv: (seen.append((url, details)) or ["email"], ""))
    client = TestClient(create_app(sessions, with_scheduler=False))

    assert client.post("/api/applications/1/fill").status_code == 400  # no name or email yet
    client.put("/api/applicant", json={"full_name": "Sam Lee", "email": "sam@example.com"})
    client.put("/api/applications/1", json={"cover_letter": "Hello"})
    assert client.post("/api/applications/1/fill").json()["status"] == "filled"
    assert seen[0][1]["cover_letter"] == "Hello" and seen[0][0].endswith("/apply")

    assert client.post("/api/applications/1/submitted").json()["job"]["status"] == "applied"
    assert [a["status"] for a in client.get("/api/applications").json()] == ["submitted"]


FORM = """<form onsubmit="window.sent=true;return false">
<label for="first_name">First Name</label><input id="first_name">
<label for="last_name">Last Name</label><input id="last_name">
<label>Email<input type="email" name="email"></label>
<label>Phone<input type="tel" id="phone" value="kept"></label>
<label>LinkedIn Profile<input name="q1"></label>
<label>Resume<input type="file" id="resume"></label>
<label>Cover Letter<textarea></textarea></label>
<label><input type="checkbox" id="consent">I agree</label>
<button>Submit</button></form>"""


def test_filler_fills_a_form_and_never_submits(tmp_path):
    sync_api = pytest.importorskip("playwright.sync_api")
    cv = tmp_path / "cv.pdf"
    cv.write_bytes(b"%PDF-1.4")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(channel="msedge")
        except sync_api.Error:
            pytest.skip("Edge is not installed")
        page = browser.new_page()
        page.set_content(FORM)
        details = {"full_name": "Sam van Lee", "email": "sam@example.com", "phone": "123",
                   "linkedin": "https://linkedin.com/in/sam", "cover_letter": "Hello"}
        filled = filler.fill_page(page, details, str(cv))
        value = lambda s: page.locator(s).input_value()

        assert (value("#first_name"), value("#last_name")) == ("Sam", "van Lee")
        assert value("[name=email]") == "sam@example.com" and value("[name=q1]").endswith("/sam")
        assert value("#phone") == "kept" and value("textarea") == "Hello" and "CV" in filled
        assert page.locator("#consent").is_checked() is False
        assert page.evaluate("window.sent") is None
        browser.close()

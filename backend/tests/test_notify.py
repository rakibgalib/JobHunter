import urllib.error
from datetime import date

import pytest

from app import notify
from app.config import load_env
from app.db import PendingAlert, Run, Search, make_session_factory
from app.pipeline.run import run_search


def row(job_id):
    return {"id": job_id, "site": "indeed", "title": f"Python Developer {job_id}", "company": f"C{job_id}",
            "job_url": f"https://example.com/{job_id}", "date_posted": date.today()}


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        search = Search(name="py", filters={"search_terms": ["python"]})
        session.add(search)
        session.commit()
    return sessions, search.id


def test_failed_alert_is_retried_then_never_repeated(setup, monkeypatch):
    sessions, search_id = setup
    sent = []

    def fail(_text):
        raise notify.NotifyError("Could not reach Telegram.")

    monkeypatch.setattr(notify, "send", fail)
    run_search(sessions, search_id, lambda _f: ([row("1")], []))
    with sessions() as session:
        assert "will retry" in session.query(Run).one().messages[0]
        assert session.query(PendingAlert).count() == 1

    monkeypatch.setattr(notify, "send", sent.append)
    run_search(sessions, search_id, lambda _f: ([row("1")], []))
    run_search(sessions, search_id, lambda _f: ([row("1")], []))
    assert len(sent) == 1 and "Python Developer 1" in sent[0]


def test_errors_never_contain_the_token(setup, monkeypatch):
    def refuse(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", refuse)
    with pytest.raises(notify.NotifyError) as error:
        notify.send("hi")
    assert "secret-token" not in str(error.value)
    assert error.value.__suppress_context__


def test_env_file_does_not_override_shell(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "from-shell")
    path = tmp_path / ".env"
    path.write_text("# note\nTELEGRAM_CHAT_ID=from-file\nTELEGRAM_BOT_TOKEN='abc'\n")
    load_env(path)
    import os

    assert (os.environ["TELEGRAM_CHAT_ID"], os.environ["TELEGRAM_BOT_TOKEN"]) == ("from-shell", "abc")

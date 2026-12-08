import csv
import io

from fastapi.testclient import TestClient

from app.db import Job, make_session_factory
from app.main import create_app


def test_export_has_only_tracked_jobs_and_no_formulas(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 't.db'}")
    with sessions() as session:
        for i, (status, title) in enumerate(
            [("applied", "=1+1"), ("saved", "Développeur, Python"), ("new", "no"), ("hidden", "no")]
        ):
            session.add(Job(
                key=str(i), site="indeed", title=title, company="Acme", location="", url="",
                description="", job_type="", is_remote=False, currency="", visa="unknown",
                date_posted="", status=status,
            ))
        session.commit()
    response = TestClient(create_app(sessions, with_scheduler=False)).get("/api/jobs/export")

    assert response.status_code == 200
    assert "tracked-jobs.csv" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert [(r["status"], r["title"]) for r in rows] == [
        ("saved", "Développeur, Python"),
        ("applied", "'=1+1"),
    ]

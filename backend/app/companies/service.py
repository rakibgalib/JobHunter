import logging

from sqlalchemy.orm import Session

from .. import notify
from ..db import Company, Job, PendingAlert, ProfileRow, utcnow
from ..pipeline.dedupe import find_existing
from ..pipeline.normalize import normalize
from ..pipeline.run import lock
from ..pipeline.score import fit
from ..profile.models import Profile
from . import boards

log = logging.getLogger(__name__)
# a company board lists every department; below this fit an opening is not stored
MIN_RELEVANCE = 30


def check(session_factory, slug: str) -> None:
    """Find the company's job board and store the openings that suit the profile."""
    with lock, session_factory() as session:
        company = session.get(Company, slug)
        if company is None:
            return
        try:
            company.board = company.board or boards.discover(company.careers_url)
            if not company.board:
                company.result = "No supported job board found. Open the careers page to look yourself."
            else:
                company.result = _store(session, boards.openings(company.board, company.title))
        except Exception as exc:  # many different sites, many different failures
            log.warning("checking %s failed: %s", slug, exc)
            session.rollback()
            company = session.get(Company, slug)
            company.result = f"Could not check: {exc}"[:300]
        company.checked_at = utcnow()
        session.commit()
        problem = notify.send_pending(session, f"openings at {company.title}")
        if problem:
            company.result = f"{company.result} ({problem})"
        session.commit()


def _store(session: Session, rows: list[dict]) -> str:
    row = session.get(ProfileRow, 1)
    profile = Profile(**row.data) if row else None
    added = relevant = 0
    for raw in rows:
        data = normalize(raw)
        if data is None:
            continue
        if profile and fit(data["title"], data["description"], profile)[0] < MIN_RELEVANCE:
            continue
        relevant += 1
        if find_existing(session, data) is None:
            job = Job(**data)
            session.add(job)
            session.flush()
            added += 1
            if notify.configured():
                session.add(PendingAlert(job_id=job.id))
    kept = f"{relevant} match your profile" if profile else "all kept, as there is no profile yet"
    return f"{len(rows)} openings, {kept}, {added} new in Jobs."

import logging
import threading

from sqlalchemy.orm import Session

from .. import notify
from ..db import Job, Match, PendingAlert, Run, Search, utcnow
from ..schemas import Filters
from ..sources import jobspy_source
from .dedupe import find_existing
from .filters import passes
from .normalize import normalize

log = logging.getLogger(__name__)
# one search at a time, to stay under the sites' rate limits
lock = threading.Lock()
# searches queued or running now, with the state of each site. Kept in memory,
# so a run cut off by closing the app does not look "running" for ever.
progress: dict[int, dict[str, str]] = {}


def run_search(session_factory, search_id: int, fetch=None) -> None:
    states = progress.setdefault(search_id, {})
    fetch = fetch or (lambda f: jobspy_source.search(f, report=states.__setitem__))
    try:
        _run(session_factory, search_id, fetch)
    finally:
        progress.pop(search_id, None)


def _run(session_factory, search_id: int, fetch) -> None:
    with lock, session_factory() as session:
        search = session.get(Search, search_id)
        if search is None:
            return
        run = Run(search_id=search_id, messages=[])
        session.add(run)
        search.last_run_at = utcnow()
        session.commit()
        try:
            from .. import personal  # here, because personal imports this module through queries

            filters = Filters(**search.filters)
            rows, run.messages = fetch(filters)
            run.found = len(rows)
            run.added = _store(session, search_id, filters, rows, personal.load(session).include_parttime)
        except Exception as exc:
            log.exception("search %s failed", search_id)
            session.rollback()
            run.messages = [f"run failed: {exc}"]
        session.commit()  # keep the results even if alerting fails
        problem = notify.send_pending(session, search.name)
        if problem:
            run.messages = [*run.messages, problem]
        run.finished_at = utcnow()
        session.commit()


def _store(session: Session, search_id: int, filters: Filters, rows: list[dict], include_parttime: bool) -> int:
    added = 0
    for row in rows:
        data = normalize(row)
        if data is None or not passes(data, filters, include_parttime=include_parttime):
            continue
        job = find_existing(session, data)
        if job is None:
            job = Job(**data)
            session.add(job)
            session.flush()
            added += 1
            if notify.configured():
                session.add(PendingAlert(job_id=job.id))
        if session.get(Match, (search_id, job.id)) is None:
            session.add(Match(search_id=search_id, job_id=job.id))
            session.flush()
    return added

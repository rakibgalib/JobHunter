import logging
import threading
from datetime import timedelta

from sqlalchemy import select

from . import organizer, personal, review
from .companies import service as companies
from .db import Company, Search, utcnow
from .mail import service as mail
from .pipeline.run import run_search

log = logging.getLogger(__name__)


def due_ids(session_factory, now=None) -> list[int]:
    now = now or utcnow()
    with session_factory() as session:
        searches = session.scalars(select(Search).where(Search.interval_hours > 0))
        return [
            s.id
            for s in searches
            if s.last_run_at is None or now - s.last_run_at >= timedelta(hours=s.interval_hours)
        ]


def due_companies(session_factory, now=None) -> list[str]:
    """Followed companies are checked once a day."""
    cutoff = (now or utcnow()) - timedelta(hours=24)
    with session_factory() as session:
        found = session.scalars(select(Company).where(Company.following))
        return [c.slug for c in found if c.checked_at is None or c.checked_at <= cutoff]


def start(session_factory, stop: threading.Event, every_seconds: int = 60) -> threading.Thread:
    def loop():
        # a run missed while the app was closed is due immediately, and runs once
        while not stop.is_set():
            try:
                for search_id in due_ids(session_factory):
                    run_search(session_factory, search_id)
                for slug in due_companies(session_factory):
                    companies.check(session_factory, slug)
                mail.sync_due(session_factory)
                organizer.remind_due(session_factory)
                review.push_urgent(session_factory)
                personal.deliver_due(session_factory)  # after the searches and mail, so it is up to date
            except Exception:
                log.exception("scheduler pass failed")
            stop.wait(every_seconds)

    thread = threading.Thread(target=loop, daemon=True, name="scheduler")
    thread.start()
    return thread

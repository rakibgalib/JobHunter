from rapidfuzz import fuzz
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import Job


def find_existing(session: Session, job: dict) -> Job | None:
    """Same posting seen before, either on this site or cross-posted on another."""
    same = session.scalar(select(Job).where(Job.key == job["key"]))
    if same or not job["company"]:
        return same
    candidates = session.scalars(
        select(Job).where(
            func.lower(Job.company) == job["company"].lower(),
            Job.site != job["site"],
        )
    )
    for other in candidates:
        if (
            fuzz.token_sort_ratio(other.title.lower(), job["title"].lower()) >= 95
            and fuzz.token_set_ratio(other.location.lower(), job["location"].lower()) >= 80
        ):
            return other
    return None

"""Reads shared by the web API and the assistant."""
import hashlib
import json

from sqlalchemy import delete, or_, select

from .db import AIScore, Job, Match, ProfileRow, Run, Search
from .pipeline.run import progress
from .pipeline.score import fit
from .profile.models import Profile
from .schemas import Filters


def columns(obj, skip=()) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in skip}


def load_profile(session):
    """The saved profile and a fingerprint of what scoring depends on."""
    row = session.get(ProfileRow, 1)
    if row is None:
        return None, ""
    profile = Profile(**row.data)
    relevant = profile.model_dump(exclude={"linkedin_url", "method"})
    return profile, hashlib.sha256(json.dumps(relevant, sort_keys=True).encode()).hexdigest()


def ranked_jobs(session, q="", status=None, search_id=None, remote=False):
    """Matching jobs, newest first, each with its score if there is a profile."""
    query = select(Job)
    query = query.where(Job.status == status if status else Job.status != "hidden")
    if q:
        like = f"%{q}%"
        query = query.where(or_(Job.title.ilike(like), Job.company.ilike(like), Job.location.ilike(like)))
    if search_id:
        query = query.join(Match, Match.job_id == Job.id).where(Match.search_id == search_id)
    if remote:
        query = query.where(Job.is_remote)
    jobs = session.scalars(query.order_by(Job.first_seen_at.desc(), Job.date_posted.desc(), Job.id.desc()))
    profile, version = load_profile(session)
    rated = {r.job_id: r for r in session.scalars(select(AIScore).where(AIScore.profile_hash == version))}
    ranked = []
    for job in jobs:
        if job.id in rated:
            score = (rated[job.id].score, rated[job.id].reason, "claude")
        elif profile:
            score = (*fit(job.title, job.description, profile), "keywords")
        else:
            score = (None, "", "")
        ranked.append((job, score))
    return ranked


def job_out(job, score, skip=("description", "key")) -> dict:
    value, reason, by = score
    return columns(job, skip=skip) | {"score": value, "score_reason": reason, "scored_by": by}


def search_out(session, search) -> dict:
    run = session.scalar(select(Run).where(Run.search_id == search.id).order_by(Run.id.desc()).limit(1))
    return columns(search) | {
        # in today's shape, so a search saved by an older version edits correctly
        "filters": Filters(**search.filters).model_dump(),
        "last_run": columns(run) if run else None,
        "running": search.id in progress,
        "progress": dict(progress.get(search.id, {})),
    }


def delete_search(session, search) -> None:
    session.execute(delete(Match).where(Match.search_id == search.id))
    session.execute(delete(Run).where(Run.search_id == search.id))
    session.delete(search)

import csv
import hashlib
import io
import json
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from typing import Literal
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import delete, func, or_, select

from . import notify, scheduler
from .companies import api as companies_api
from .config import load_env
from .db import AIScore, Job, Match, Run, Search, make_session_factory, ProfileRow
from .pipeline.run import run_search
from .pipeline.score import fit
from .profile import api as profile_api
from .profile import claude, claude_score
from .profile.models import Profile
from .schemas import SearchIn, Status, StatusIn

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
TRACKED = ("saved", "applied", "interview", "offer", "rejected")
EXPORT_COLUMNS = (
    "status", "title", "company", "location", "site", "salary_min", "salary_max",
    "currency", "date_posted", "url",
)


def _cell(value):
    # adverts are outside text: stop a spreadsheet from running one as a formula
    if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def _columns(obj, skip=()) -> dict:
    return {c.name: getattr(obj, c.name) for c in obj.__table__.columns if c.name not in skip}


def create_app(session_factory=None, with_scheduler=True) -> FastAPI:
    if session_factory is None:
        load_env()
    sessions = session_factory or make_session_factory()

    @asynccontextmanager
    async def lifespan(_app):
        stop = threading.Event()
        if with_scheduler:
            scheduler.start(sessions, stop)
        yield
        stop.set()

    app = FastAPI(title="Job Portal", lifespan=lifespan)
    # no login, so only answer requests addressed to this machine
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def block_other_websites(request: Request, call_next):
        # a page on another site can post to localhost, so check where writes come from
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin:
            if urlsplit(origin).hostname not in ("127.0.0.1", "localhost"):
                return JSONResponse({"detail": "cross-site request refused"}, status_code=403)
        return await call_next(request)

    app.include_router(profile_api.router(sessions))
    app.include_router(companies_api.router(sessions))

    @app.get("/api/alerts")
    def alert_settings():
        return {"configured": notify.configured(), "min_score": notify.min_score()}

    @app.post("/api/alerts/test")
    def test_alert():
        try:
            notify.send("Job Portal test message. Alerts are working.")
        except notify.NotifyError as exc:
            raise HTTPException(502, str(exc)) from exc
        return {"sent": True}

    def _get(session, model, item_id):
        item = session.get(model, item_id)
        if item is None:
            raise HTTPException(404, "not found")
        return item

    def _search_out(session, search):
        run = session.scalar(
            select(Run).where(Run.search_id == search.id).order_by(Run.id.desc()).limit(1)
        )
        return _columns(search) | {"last_run": _columns(run) if run else None}

    @app.get("/api/searches")
    def list_searches():
        with sessions() as session:
            return [_search_out(session, s) for s in session.scalars(select(Search).order_by(Search.id))]

    @app.post("/api/searches", status_code=201)
    def create_search(body: SearchIn):
        with sessions() as session:
            search = Search(**body.model_dump())
            session.add(search)
            session.commit()
            return _search_out(session, search)

    @app.put("/api/searches/{search_id}")
    def update_search(search_id: int, body: SearchIn):
        with sessions() as session:
            search = _get(session, Search, search_id)
            for name, value in body.model_dump().items():
                setattr(search, name, value)
            session.commit()
            return _search_out(session, search)

    @app.delete("/api/searches/{search_id}", status_code=204)
    def delete_search(search_id: int):
        with sessions() as session:
            search = _get(session, Search, search_id)
            session.execute(delete(Match).where(Match.search_id == search_id))
            session.execute(delete(Run).where(Run.search_id == search_id))
            session.delete(search)
            session.commit()

    @app.post("/api/searches/{search_id}/run", status_code=202)
    def run_now(search_id: int, tasks: BackgroundTasks):
        with sessions() as session:
            _get(session, Search, search_id)
        tasks.add_task(run_search, sessions, search_id)
        return {"started": True}

    def _profile(session):
        """The saved profile and a fingerprint of what scoring depends on."""
        row = session.get(ProfileRow, 1)
        if row is None:
            return None, ""
        profile = Profile(**row.data)
        relevant = profile.model_dump(exclude={"linkedin_url", "method"})
        return profile, hashlib.sha256(json.dumps(relevant, sort_keys=True).encode()).hexdigest()

    def _ranked(session, q, status, search_id, remote):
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
        profile, version = _profile(session)
        rated = {
            r.job_id: r for r in session.scalars(select(AIScore).where(AIScore.profile_hash == version))
        }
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

    def _job_out(job, score, skip=("description", "key")):
        value, reason, by = score
        return _columns(job, skip=skip) | {"score": value, "score_reason": reason, "scored_by": by}

    @app.get("/api/jobs")
    def list_jobs(
        q: str = "",
        status: Status | None = None,
        search_id: int | None = None,
        remote: bool = False,
        sort: Literal["fit", "newest"] = "fit",
        min_score: int = Query(0, ge=0, le=100),
        limit: int = Query(50, ge=1, le=200),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as session:
            ranked = _ranked(session, q, status, search_id, remote)
            has_profile = session.get(ProfileRow, 1) is not None
            if min_score and has_profile:
                ranked = [r for r in ranked if r[1][0] >= min_score]
            if sort == "fit" and has_profile:
                ranked.sort(key=lambda r: -r[1][0])  # stable: ties stay newest first
            return {
                "total": len(ranked),
                "has_profile": has_profile,
                "ai_available": claude.available(),
                "items": [_job_out(*r) for r in ranked[offset : offset + limit]],
            }

    @app.post("/api/jobs/score")
    def score_with_claude(
        q: str = "", status: Status | None = None, search_id: int | None = None, remote: bool = False
    ):
        with sessions() as session:
            profile, version = _profile(session)
            if profile is None:
                raise HTTPException(400, "Add your profile first.")
            ranked = _ranked(session, q, status, search_id, remote)
            todo = sorted(
                (r for r in ranked if r[1][2] != "claude" and r[0].description),
                key=lambda r: -r[1][0],
            )[: claude_score.BATCH]
            if not todo:
                return {"scored": 0}
            adverts = [
                {"job_id": j.id, "title": j.title, "company": j.company, "location": j.location,
                 "job_type": j.job_type, "description": j.description}
                for j, _ in todo
            ]
            try:
                ratings = claude_score.rate(profile, adverts)
            except claude.AIError as exc:
                raise HTTPException(502, str(exc)) from exc
            for job_id, (value, reason) in ratings.items():
                session.merge(AIScore(job_id=job_id, profile_hash=version, score=value, reason=reason))
            session.commit()
            return {"scored": len(ratings)}

    @app.get("/api/jobs/export")  # must stay above /api/jobs/{job_id}
    def export_tracked():
        with sessions() as session:
            jobs = session.scalars(
                select(Job).where(Job.status.in_(TRACKED)).order_by(Job.first_seen_at.desc(), Job.id.desc())
            ).all()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(EXPORT_COLUMNS)
        for job in sorted(jobs, key=lambda j: TRACKED.index(j.status)):
            writer.writerow([_cell(getattr(job, name)) for name in EXPORT_COLUMNS])
        return Response(
            out.getvalue().encode("utf-8-sig"),  # the BOM makes Excel read it as UTF-8
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="tracked-jobs.csv"'},
        )

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: int):
        with sessions() as session:
            return _columns(_get(session, Job, job_id))

    @app.patch("/api/jobs/{job_id}")
    def set_status(job_id: int, body: StatusIn):
        with sessions() as session:
            job = _get(session, Job, job_id)
            job.status = body.status
            session.commit()
            return _columns(job, skip=("description", "key"))

    if FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="web")
    return app

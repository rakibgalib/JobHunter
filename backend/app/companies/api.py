import tarfile

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select

from ..db import Company, ProfileRow
from . import directory, service


class Follow(BaseModel):
    following: bool


def _out(company: Company, matched: list[str]) -> dict:
    return {c.name: getattr(company, c.name) for c in company.__table__.columns} | {"matched": matched}


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api/companies")

    @api.post("/sync")
    def sync():
        try:
            found = directory.parse(directory.download())
            readme = directory.download(directory.RELOCATION).decode("utf-8", "replace")
            found += directory.parse_relocation(readme)
        except (OSError, tarfile.TarError) as exc:
            raise HTTPException(502, f"Could not download the company list: {exc}") from exc
        if not found:
            raise HTTPException(502, "The download held no companies.")
        with sessions() as session:
            for data in found:
                company = session.get(Company, data["slug"])
                if company is None:
                    session.add(Company(**data))
                    continue
                if company.careers_url != data["careers_url"]:
                    company.board = ""  # moved, so look again
                for name, value in data.items():
                    setattr(company, name, value)
            session.commit()
        return {"companies": len(found)}

    @api.get("")
    def list_companies(
        q: str = "",
        region: str = "",
        following: bool = False,
        limit: int = Query(30, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ):
        with sessions() as session:
            query = select(Company).order_by(Company.title)
            if q:
                query = query.where(Company.title.ilike(f"%{q}%"))
            if region:
                query = query.where(Company.region == region)
            if following:
                query = query.where(Company.following)
            row = session.get(ProfileRow, 1)
            skills = {s.lower() for s in row.data["skills"]} if row else set()
            ranked = [(c, [t for t in c.technologies if t.lower() in skills]) for c in session.scalars(query)]
            ranked.sort(key=lambda item: -len(item[1]))
            return {"total": len(ranked), "items": [_out(*r) for r in ranked[offset : offset + limit]]}

    def _get(session, slug):
        company = session.get(Company, slug)
        if company is None:
            raise HTTPException(404, "not found")
        return company

    @api.patch("/{slug}")
    def follow(slug: str, body: Follow):
        with sessions() as session:
            _get(session, slug).following = body.following
            session.commit()
        return {"following": body.following}

    @api.post("/{slug}/check", status_code=202)
    def check(slug: str, tasks: BackgroundTasks):
        with sessions() as session:
            _get(session, slug)
        tasks.add_task(service.check, sessions, slug)
        return {"started": True}

    return api

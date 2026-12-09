from fastapi import APIRouter, Form, HTTPException, UploadFile

from ..db import ProfileRow
from . import claude, keywords
from .extract import MAX_BYTES, CVError, extract_text, redact
from .models import Profile


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api/profile")

    def save(profile: Profile) -> Profile:
        with sessions() as session:
            session.merge(ProfileRow(id=1, data=profile.model_dump()))
            session.commit()
        return profile

    def load() -> Profile | None:
        with sessions() as session:
            row = session.get(ProfileRow, 1)
            return Profile(**row.data) if row else None

    @api.get("")
    def get_profile():
        return {"profile": load(), "ai_available": claude.available(), "ai_model": claude.model()}

    @api.put("")
    def put_profile(profile: Profile):
        return save(profile)

    @api.delete("", status_code=204)
    def delete_profile():
        with sessions() as session:
            row = session.get(ProfileRow, 1)
            if row:
                session.delete(row)
                session.commit()

    # a plain def runs in a worker thread, so a slow AI call does not block the portal
    @api.post("/upload")
    def upload(file: UploadFile, use_ai: bool = Form(False)):
        try:
            text = extract_text(file.filename or "", file.file.read(MAX_BYTES + 1))
            data = claude.parse(redact(text)) if use_ai else keywords.parse(text)
        except CVError as exc:
            raise HTTPException(400, str(exc)) from exc
        except claude.AIError as exc:
            raise HTTPException(502, str(exc)) from exc
        old = load()
        return save(
            Profile(
                **data.model_dump(),
                method="claude" if use_ai else "keywords",
                linkedin_url=old.linkedin_url if old else "",
            )
        )

    return api

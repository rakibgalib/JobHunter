import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..db import Email, SentMail
from ..profile import claude
from ..queries import columns
from . import gmail, service

Category = Literal["interview", "recruiter", "client", "other", "unsorted"]
SIGN_IN_MINUTES = 10


class DraftIn(BaseModel):
    instructions: str = Field("", max_length=1000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=6000)
    instructions: str = Field("", max_length=1000)


class EmailStatus(BaseModel):
    status: Literal["new", "done"]


def _redirect_uri(request: Request) -> str:
    # must match the address registered in Google Cloud exactly
    return f"http://127.0.0.1:{request.url.port or 8000}/api/mail/callback"


def email_out(email: Email, full: bool = False) -> dict:
    data = columns(email, skip=("references", "message_id", "thread_id"))
    if not full:
        data.pop("body")
    return data


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api/mail")
    pending: dict[str, tuple[str, float]] = {}  # sign-in state -> (PKCE verifier, started)

    def _fail(exc: Exception):
        if isinstance(exc, service.Paused):
            raise HTTPException(409, str(exc)) from exc
        if isinstance(exc, ValueError):
            raise HTTPException(400, str(exc)) from exc
        if isinstance(exc, claude.AIError):
            raise HTTPException(502, str(exc)) from exc
        raise HTTPException(502, str(exc)) from exc

    @api.get("/status")
    def status(request: Request):
        with sessions() as session:
            found = service.account(session)
            return {
                "configured": gmail.configured(), "redirect_uri": _redirect_uri(request),
                "address": found.address if found else None, "synced_at": found.synced_at if found else None,
            }

    @api.get("/connect")
    def connect(request: Request):
        if not gmail.configured():
            raise HTTPException(400, "Add the Google client id and secret on the Settings page first.")
        now = time.monotonic()
        for state in [s for s, (_, at) in pending.items() if now - at > SIGN_IN_MINUTES * 60]:
            pending.pop(state)
        state, verifier, challenge = gmail.new_verifier()
        pending[state] = (verifier, now)
        return RedirectResponse(gmail.auth_url(_redirect_uri(request), state, challenge))

    @api.get("/callback")
    def callback(request: Request, state: str = "", code: str = "", error: str = ""):
        found = pending.pop(state, None)
        if found is None or time.monotonic() - found[1] > SIGN_IN_MINUTES * 60:
            return RedirectResponse("/#/mail?connect=expired")
        if error or not code:
            return RedirectResponse("/#/mail?connect=cancelled")
        client = gmail.Gmail()
        try:
            refresh_token = client.exchange(code, found[0], _redirect_uri(request))
            address = client.address()
            with sessions() as session:
                service.connect(session, refresh_token, address)
        except (gmail.MailError, OSError, RuntimeError):
            return RedirectResponse("/#/mail?connect=failed")
        return RedirectResponse("/#/mail?connect=ok")

    @api.post("/disconnect", status_code=204)
    def disconnect():
        with sessions() as session:
            service.disconnect(session)

    @api.post("/sync")
    def sync():
        try:
            return service.sync(sessions)
        except (gmail.MailError, OSError) as exc:
            _fail(exc)

    @api.post("/sort")
    def sort():
        if not claude.available():
            raise HTTPException(503, f"Sorting needs a {claude.provider()} API key. Add it on the Settings page.")
        try:
            return {"sorted": service.sort_unsorted(sessions)}
        except claude.AIError as exc:
            _fail(exc)

    @api.post("/chat-draft")
    def chat_draft(body: ChatIn):
        if not claude.available():
            raise HTTPException(503, f"Drafting needs a {claude.provider()} API key. Add it on the Settings page.")
        with sessions() as session:
            try:
                return {"reply": service.draft_chat(session, body.message, body.instructions)}
            except claude.AIError as exc:
                _fail(exc)

    @api.get("")
    def list_mail(category: Category | None = None, status: Literal["new", "done"] | None = None, limit: int = 100):
        with sessions() as session:
            query = select(Email).order_by(Email.received_at.desc()).limit(min(max(limit, 1), 500))
            if category:
                query = query.where(Email.category == category)
            if status:
                query = query.where(Email.status == status)
            return [email_out(e) for e in session.scalars(query)]

    @api.get("/sent")
    def sent():
        with sessions() as session:
            return [columns(s) for s in session.scalars(select(SentMail).order_by(SentMail.sent_at.desc()).limit(200))]

    def _email(session, email_id: int) -> Email:
        email = session.get(Email, email_id)
        if email is None:
            raise HTTPException(404, "no such email")
        return email

    @api.get("/{email_id}")
    def read(email_id: int):
        with sessions() as session:
            return email_out(_email(session, email_id), full=True)

    @api.patch("/{email_id}")
    def set_status(email_id: int, body: EmailStatus):
        with sessions() as session:
            email = _email(session, email_id)
            email.status = body.status
            session.commit()
            return email_out(email)

    @api.post("/{email_id}/draft")
    def draft(email_id: int, body: DraftIn):
        if not claude.available():
            raise HTTPException(503, f"Drafting needs a {claude.provider()} API key. Add it on the Settings page.")
        with sessions() as session:
            try:
                held = service.draft_reply(session, _email(session, email_id), body.instructions)
            except (ValueError, claude.AIError) as exc:
                _fail(exc)
            return columns(held)

    return api

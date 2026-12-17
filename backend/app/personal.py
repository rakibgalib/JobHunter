"""Your settings, what the assistant remembers, and the morning summary."""
import logging
import os
import re
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from . import config, notify, organizer
from .profile import claude, claudecode, gemini
from .profile.errors import AIError
from .db import Approval, Briefing, Email, Job, Memory, Search, SettingsRow, utcnow
from .queries import columns, ranked_jobs, search_out

log = logging.getLogger(__name__)
KEYS = ("GEMINI_API_KEY", "OPENROUTER_API_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "JOOBLE_KEYS",
        "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET")
MAX_MEMORIES = 50


class Settings(BaseModel):
    name: str = Field("", max_length=60)
    home_country: str = Field("", max_length=60)
    target_countries: str = Field("", max_length=300)
    target_roles: str = Field("", max_length=300)
    include_parttime: bool = True  # off: every search leaves out part-time jobs
    language: Literal["en-US", "en-GB", "bn-BD"] = "en-US"
    briefing_on: bool = True
    briefing_time: str = Field("08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    briefing_telegram: bool = False
    outgoing_paused: bool = False  # on: nothing is sent, even when approved


class MemoryIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)

    @field_validator("text")
    @classmethod
    def one_line(cls, value):
        value = " ".join(value.split())
        if not value:
            raise ValueError("nothing to remember")
        return value


class Keys(BaseModel):
    """Leave a key out to keep it. Send "" to remove it."""

    GEMINI_API_KEY: str | None = None  # Google AI Studio
    OPENROUTER_API_KEY: str | None = None
    TELEGRAM_BOT_TOKEN: str | None = None
    TELEGRAM_CHAT_ID: str | None = None
    JOOBLE_KEYS: str | None = None  # country:key pairs, such as my:KEY,sg:KEY
    GOOGLE_CLIENT_ID: str | None = None  # Gmail sign-in, from Google Cloud
    GOOGLE_CLIENT_SECRET: str | None = None

    @field_validator("*")
    @classmethod
    def plain(cls, value, info):
        if value is None or not value.strip():
            return value if value is None else ""
        value = value.strip()
        if info.field_name == "JOOBLE_KEYS":
            pairs = [p for p in re.split(r"[,\s]+", value) if p]
            if not pairs or len(pairs) > 60 or not all(re.fullmatch(r"[A-Za-z]{2}:[A-Za-z0-9_\-]{1,100}", p) for p in pairs):
                raise ValueError("write each key as country:key, such as my:abc123, separated by commas")
            return ",".join(p[:2].lower() + p[2:] for p in pairs)
        if not re.fullmatch(r"[A-Za-z0-9_:@.\-]{1,300}", value):
            raise ValueError("this does not look like a key")
        return value


class ModelChoice(BaseModel):
    model: str = Field(pattern=r"^[A-Za-z0-9._:~/\-]{1,200}$")


def load(session) -> Settings:
    row = session.get(SettingsRow, 1)
    return Settings(**row.data) if row else Settings()


def save(session, settings: Settings) -> Settings:
    session.merge(SettingsRow(id=1, data=settings.model_dump()))
    session.commit()
    return settings


def memories(session) -> list[Memory]:
    return list(session.scalars(select(Memory).order_by(Memory.id)))


def remember(session, text: str) -> Memory:
    text = MemoryIn(text=text).text
    if session.scalar(select(func.count()).select_from(Memory)) >= MAX_MEMORIES:
        raise ValueError("memory is full; delete something on the Settings page")
    item = Memory(text=text)
    session.add(item)
    session.commit()
    return item


def about_user(session) -> str:
    """Told to the assistant at the start of a conversation."""
    s = load(session)
    lines = [
        f"{label}: {value}"
        for label, value in (("Name", s.name), ("Home country", s.home_country),
                             ("Target countries", s.target_countries), ("Target roles", s.target_roles))
        if value
    ]
    lines.append(f"Part-time jobs: {'wanted' if s.include_parttime else 'not wanted (left out of searches)'}")
    if s.language == "bn-BD":
        lines.append("Reply in Bangla.")
    lines += [f"Remembered #{m.id}: {m.text}" for m in memories(session)]
    return "\n".join(lines)


def compose(session) -> str:
    """Built from the database alone, so it needs no AI and costs nothing."""
    s = load(session)
    since = utcnow() - timedelta(hours=24)
    ranked = ranked_jobs(session)
    fresh = [r for r in ranked if r[0].first_seen_at >= since]
    if fresh and fresh[0][1][0] is not None:
        fresh.sort(key=lambda r: -r[1][0])
    counts = dict(session.execute(select(Job.status, func.count()).group_by(Job.status)).all())

    lines = [f"Good morning{', ' + s.name if s.name else ''}."]
    lines.append(f"{len(fresh)} new job{'' if len(fresh) == 1 else 's'} in the last 24 hours.")
    for job, score in fresh[:3]:
        fit = f" ({score[0]}% fit)" if score[0] is not None else ""
        lines.append(f"- {job.title[:120]} at {job.company[:80] or 'an unnamed company'}{fit}.")
    tracked = [f"{counts[name]} {label}" for name, label in
               (("interview", "at interview stage"), ("offer", "with an offer"),
                ("applied", "applied and waiting"), ("saved", "saved but not applied for"))
               if counts.get(name)]
    if tracked:
        lines.append("In your tracker: " + ", ".join(tracked) + ".")
    mail = dict(session.execute(
        select(Email.category, func.count()).where(Email.status == "new", Email.received_at >= since).group_by(Email.category)
    ).all())
    waiting = [f"{mail[c]} {label}" for c, label in (("interview", "about interviews"), ("recruiter", "from recruiters"), ("client", "from clients")) if mail.get(c)]
    if waiting:
        lines.append("New email: " + ", ".join(waiting) + ".")
    lines += organizer.summary_lines(session)
    held = session.scalar(select(func.count()).select_from(Approval).where(Approval.status == "pending"))
    if held:
        lines.append(f"{held} thing{' is' if held == 1 else 's are'} waiting for your decision.")
    for search in session.scalars(select(Search).order_by(Search.id)):
        run = search_out(session, search)["last_run"]
        if run and run["messages"]:
            lines.append(f"The search {search.name} had problems on its last run.")
    return "\n".join(lines)


def deliver_due(sessions, now: datetime | None = None) -> bool:
    """Make today's summary once its time has passed. A PC that was off catches up on start."""
    now = now or datetime.now()  # the time you set is this computer's local time
    today = now.date().isoformat()
    with sessions() as session:
        s = load(session)
        if not s.briefing_on or now.strftime("%H:%M") < s.briefing_time or session.get(Briefing, today):
            return False
        item = Briefing(day=today, text=compose(session))
        session.add(item)
        session.commit()
        if s.briefing_telegram:
            try:
                notify.send(item.text)
                item.delivery = "Sent to Telegram."
            except notify.NotifyError as exc:
                log.warning("summary not sent: %s", exc)
                item.delivery = f"Not sent to Telegram: {exc}"
            session.commit()
    return True


def save_keys(changes: dict[str, str]) -> None:
    """Rewrite only the named lines of .env, keeping everything else."""
    path = config.ENV_FILE
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []
    lines = [line for line in lines if line.partition("=")[0].strip() not in changes]
    lines += [f"{name}={value}" for name, value in changes.items() if value]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, value in changes.items():
        if value:
            os.environ[name] = value
        else:
            os.environ.pop(name, None)


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api")

    def key_state():
        return {name: bool(os.environ.get(name)) for name in KEYS}  # never the values

    @api.get("/settings")
    def get_settings():
        with sessions() as session:
            return {"settings": load(session), "keys": key_state()}

    @api.put("/settings")
    def put_settings(body: Settings):
        with sessions() as session:
            return save(session, body)

    @api.put("/keys")
    def put_keys(body: Keys):
        changes = body.model_dump(exclude_none=True)
        if changes:
            try:
                save_keys(changes)
            except OSError as exc:
                raise HTTPException(500, f"Could not write backend\\.env: {exc.strerror}") from exc
        return key_state()

    @api.get("/models")
    def models():
        out = {"current": claude.model(), "direct": [{"id": i, "name": n} for i, n in claude.DIRECT_MODELS.items()],
               "gemini": [], "openrouter": [], "problem": ""}
        sources = {"openrouter": claude.catalogue}
        if os.environ.get("GEMINI_API_KEY"):
            sources["gemini"] = gemini.models
        for name, fetch in sources.items():  # one failing list does not hide the other
            try:
                out[name] = fetch()
            except claude.AIError as exc:
                out["problem"] = f"{out['problem']} {exc}".strip()
        return out

    @api.get("/claude-code")
    def claude_code_status():
        return claudecode.status(fresh=True)

    @api.post("/claude-code/sign-in", status_code=202)
    def claude_code_sign_in():
        try:
            claudecode.sign_in()  # opens the browser on this computer
        except AIError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"opened": True}

    @api.post("/claude-code/sign-out")
    def claude_code_sign_out():
        try:
            claudecode.sign_out()
        except AIError as exc:
            raise HTTPException(400, str(exc)) from exc
        return claudecode.status(fresh=True)

    @api.put("/model")
    def put_model(body: ModelChoice):
        try:
            save_keys({"PORTAL_AI_MODEL": body.model})
        except OSError as exc:
            raise HTTPException(500, f"Could not write backend\\.env: {exc.strerror}") from exc
        return {"current": claude.model()}

    @api.get("/memories")
    def list_memories():
        with sessions() as session:
            return [columns(m) for m in memories(session)]

    @api.post("/memories", status_code=201)
    def add_memory(body: MemoryIn):
        with sessions() as session:
            try:
                return columns(remember(session, body.text))
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc

    @api.delete("/memories/{memory_id}", status_code=204)
    def delete_memory(memory_id: int):
        with sessions() as session:
            item = session.get(Memory, memory_id)
            if item:
                session.delete(item)
                session.commit()

    @api.get("/briefing")
    def briefing():
        today = datetime.now().date().isoformat()
        with sessions() as session:
            item = session.get(Briefing, today)
            if item:
                return {"text": item.text, "delivery": item.delivery, "scheduled": True}
            return {"text": compose(session), "delivery": "", "scheduled": False}

    return api

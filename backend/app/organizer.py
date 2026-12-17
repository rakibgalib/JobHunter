"""Tasks and reminders, freelance leads, and money in and out."""
import logging
import os
import sqlite3
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from starlette.background import BackgroundTask

from . import notify
from .db import Entry, Lead, Task
from .queries import columns

log = logging.getLogger(__name__)
STAGES = ("lead", "proposal", "won", "paid", "lost")
Stage = Literal["lead", "proposal", "won", "paid", "lost"]


def parse_when(value: str) -> datetime | None:
    """A task's due time. A date alone means 09:00 that day."""
    if not value:
        return None
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        return None
    return when if "T" in value or " " in value else when.replace(hour=9)


def _day(value: str) -> str:
    value = value.strip()
    if value:
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError("use a date like 2026-12-31") from None
    return value


def _when(value: str) -> str:
    value = value.strip()
    if value and parse_when(value) is None:
        raise ValueError("use a date like 2026-12-31 or a time like 2026-12-31T15:00")
    return value


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    due: str = Field("", description="Local date 2026-12-31 or time 2026-12-31T15:00; empty for none")
    notes: str = Field("", max_length=2000)

    @field_validator("due")
    @classmethod
    def _check(cls, v):
        return _when(v)


class TaskPatch(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    due: str | None = None
    notes: str | None = Field(None, max_length=2000)
    done: bool | None = None

    @field_validator("due")
    @classmethod
    def _check(cls, v):
        return v if v is None else _when(v)


class LeadIn(BaseModel):
    client: str = Field(min_length=1, max_length=120)
    title: str = Field("", max_length=200)
    platform: str = Field("", max_length=60)
    url: str = Field("", max_length=500)
    stage: Stage = "lead"
    value: float | None = Field(None, ge=0)
    currency: str = Field("USD", min_length=3, max_length=3)
    follow_up: str = ""
    notes: str = Field("", max_length=2000)

    @field_validator("follow_up")
    @classmethod
    def _check(cls, v):
        return _day(v)


class LeadPatch(BaseModel):
    client: str | None = Field(None, min_length=1, max_length=120)
    title: str | None = Field(None, max_length=200)
    platform: str | None = Field(None, max_length=60)
    url: str | None = Field(None, max_length=500)
    stage: Stage | None = None
    value: float | None = Field(None, ge=0)
    currency: str | None = Field(None, min_length=3, max_length=3)
    follow_up: str | None = None
    notes: str | None = Field(None, max_length=2000)

    @field_validator("follow_up")
    @classmethod
    def _check(cls, v):
        return v if v is None else _day(v)


class EntryIn(BaseModel):
    kind: Literal["income", "expense"]
    amount: float = Field(gt=0, le=1e9)
    currency: str = Field("USD", min_length=3, max_length=3)
    who: str = Field("", max_length=120)
    note: str = Field("", max_length=300)
    day: str = ""

    @field_validator("day")
    @classmethod
    def _check(cls, v):
        return _day(v)


def today() -> str:
    return datetime.now().date().isoformat()


def _apply(obj, patch: BaseModel):
    for name, value in patch.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(obj, name, value)


def _need(session, model, item_id):
    item = session.get(model, item_id)
    if item is None:
        raise LookupError(f"no {model.__name__.lower()} with id {item_id}")
    return item


# tasks
def add_task(session, a: TaskIn) -> Task:
    task = Task(**a.model_dump())
    session.add(task)
    session.commit()
    return task


def update_task(session, task_id: int, patch: TaskPatch) -> Task:
    task = _need(session, Task, task_id)
    _apply(task, patch)
    if patch.due is not None:
        task.reminded = False  # a new time gets its own reminder
    session.commit()
    return task


def list_tasks(session, include_done=False) -> list[Task]:
    tasks = session.scalars(select(Task).where(Task.done == False if not include_done else True)).all()  # noqa: E712
    return sorted(tasks, key=lambda t: (t.done, parse_when(t.due) or datetime.max, t.id))


def due_tasks(session, now: datetime | None = None) -> list[Task]:
    now = now or datetime.now()
    return [t for t in list_tasks(session) if (w := parse_when(t.due)) and w <= now]


def remind_due(sessions, now: datetime | None = None) -> int:
    """Send each overdue task to Telegram once. Without Telegram they only show on screen."""
    if not notify.configured():
        return 0
    sent = 0
    with sessions() as session:
        for task in due_tasks(session, now):
            if task.reminded:
                continue
            try:
                notify.send(f"Reminder: {task.title}" + (f"\n{task.notes}" if task.notes else ""))
            except notify.NotifyError as exc:
                log.warning("reminder not sent: %s", exc)
                break
            task.reminded = True
            sent += 1
        session.commit()
    return sent


# leads
def add_lead(session, a: LeadIn) -> Lead:
    lead = Lead(**a.model_dump())
    session.add(lead)
    session.commit()
    return lead


def update_lead(session, lead_id: int, patch: LeadPatch) -> Lead:
    from .db import utcnow
    lead = _need(session, Lead, lead_id)
    _apply(lead, patch)
    lead.updated_at = utcnow()
    session.commit()
    return lead


def list_leads(session, stage: str | None = None) -> list[Lead]:
    query = select(Lead).order_by(Lead.updated_at.desc())
    if stage:
        query = query.where(Lead.stage == stage)
    return list(session.scalars(query))


def leads_to_follow_up(session, on: str | None = None) -> list[Lead]:
    on = on or today()
    return [l for l in list_leads(session) if l.stage in ("lead", "proposal") and l.follow_up and l.follow_up <= on]


# money
def log_money(session, a: EntryIn) -> Entry:
    data = a.model_dump()
    data["day"] = data["day"] or today()
    entry = Entry(**data)
    session.add(entry)
    session.commit()
    return entry


def money_summary(session, month: str | None = None) -> dict:
    """Totals per currency for a month "YYYY-MM" (default this month); amounts of different currencies are never added."""
    month = month or today()[:7]
    rows = session.execute(
        select(Entry.kind, Entry.currency, func.sum(Entry.amount))
        .where(Entry.day.like(f"{month}%")).group_by(Entry.kind, Entry.currency)
    ).all()
    out: dict[str, dict] = {}
    for kind, currency, total in rows:
        out.setdefault(currency, {"income": 0.0, "expense": 0.0})[kind] = round(total, 2)
    for totals in out.values():
        totals["net"] = round(totals["income"] - totals["expense"], 2)
    return {"month": month, "by_currency": out}


def money_summary_range(session, first_day: str) -> dict:
    """Totals per currency from first_day (YYYY-MM-DD) onward."""
    out: dict[str, dict] = {}
    for kind, currency, total in session.execute(
        select(Entry.kind, Entry.currency, func.sum(Entry.amount)).where(Entry.day >= first_day).group_by(Entry.kind, Entry.currency)
    ):
        out.setdefault(currency, {"income": 0.0, "expense": 0.0})[kind] = round(total, 2)
    for totals in out.values():
        totals["net"] = round(totals["income"] - totals["expense"], 2)
    return out


def invoice_text(session, client: str, currency: str = "USD") -> str:
    """A plain-text invoice for the income logged against a client this year."""
    year = today()[:4]
    rows = session.scalars(
        select(Entry).where(Entry.kind == "income", Entry.who.ilike(client), Entry.currency == currency.upper(),
                            Entry.day.like(f"{year}%")).order_by(Entry.day)
    ).all()
    if not rows:
        raise LookupError(f"no income logged for {client} in {currency.upper()} this year")
    lines = [f"INVOICE", f"Date: {today()}", f"To: {client}", ""]
    lines += [f"{e.day}  {e.note or 'Services'}  {e.amount:,.2f} {e.currency}" for e in rows]
    lines += ["", f"Total: {sum(e.amount for e in rows):,.2f} {currency.upper()}"]
    return "\n".join(lines)


def summary_lines(session) -> list[str]:
    lines = []
    due = due_tasks(session)
    if due:
        lines.append(f"{len(due)} task{'' if len(due) == 1 else 's'} due or overdue: " + "; ".join(t.title[:60] for t in due[:3]) + ".")
    soon = [t for t in list_tasks(session) if (w := parse_when(t.due)) and w.date() == datetime.now().date() and t not in due]
    if soon:
        lines.append(f"Later today: " + "; ".join(t.title[:60] for t in soon[:3]) + ".")
    follow = leads_to_follow_up(session)
    if follow:
        lines.append("Time to follow up with: " + ", ".join(l.client[:40] for l in follow[:3]) + ".")
    return lines


def backup_file() -> Path:
    """A consistent copy of the database, taken while the app runs."""
    from .db import DEFAULT_URL
    url = os.environ.get("PORTAL_DB_URL", DEFAULT_URL)
    source = Path(url.removeprefix("sqlite:///"))
    handle, name = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    src, dst = sqlite3.connect(source), sqlite3.connect(name)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    return Path(name)


def router(sessions) -> APIRouter:
    api = APIRouter(prefix="/api")

    def guard(fn):
        try:
            return fn()
        except LookupError as exc:
            raise HTTPException(404, str(exc)) from exc

    @api.get("/tasks")
    def tasks(done: bool = False):
        with sessions() as session:
            overdue = {t.id for t in due_tasks(session)}
            return [columns(t) | {"overdue": t.id in overdue} for t in list_tasks(session, include_done=done)]

    @api.post("/tasks", status_code=201)
    def create_task(body: TaskIn):
        with sessions() as session:
            return columns(add_task(session, body))

    @api.patch("/tasks/{task_id}")
    def patch_task(task_id: int, body: TaskPatch):
        with sessions() as session:
            return guard(lambda: columns(update_task(session, task_id, body)))

    @api.delete("/tasks/{task_id}", status_code=204)
    def delete_task(task_id: int):
        with sessions() as session:
            if task := session.get(Task, task_id):
                session.delete(task)
                session.commit()

    @api.get("/leads")
    def leads():
        with sessions() as session:
            late = {l.id for l in leads_to_follow_up(session)}
            return [columns(l) | {"follow_up_due": l.id in late} for l in list_leads(session)]

    @api.post("/leads", status_code=201)
    def create_lead(body: LeadIn):
        with sessions() as session:
            return columns(add_lead(session, body))

    @api.patch("/leads/{lead_id}")
    def patch_lead(lead_id: int, body: LeadPatch):
        with sessions() as session:
            return guard(lambda: columns(update_lead(session, lead_id, body)))

    @api.delete("/leads/{lead_id}", status_code=204)
    def delete_lead(lead_id: int):
        with sessions() as session:
            if lead := session.get(Lead, lead_id):
                session.delete(lead)
                session.commit()

    @api.get("/money")
    def money(month: str = ""):
        with sessions() as session:
            entries = session.scalars(select(Entry).order_by(Entry.day.desc(), Entry.id.desc()).limit(200)).all()
            return {"summary": money_summary(session, month or None), "entries": [columns(e) for e in entries]}

    @api.post("/money", status_code=201)
    def create_entry(body: EntryIn):
        with sessions() as session:
            return columns(log_money(session, body))

    @api.delete("/money/{entry_id}", status_code=204)
    def delete_entry(entry_id: int):
        with sessions() as session:
            if entry := session.get(Entry, entry_id):
                session.delete(entry)
                session.commit()

    @api.get("/invoice")
    def invoice(client: str, currency: str = "USD"):
        with sessions() as session:
            return {"text": guard(lambda: invoice_text(session, client, currency))}

    @api.get("/review")
    def review(days: int = 7):
        from . import review as looking_back
        with sessions() as session:
            return {"text": looking_back.build(session, max(1, min(days, 90)))}

    @api.get("/backup")
    def backup():
        path = backup_file()
        return FileResponse(path, filename=f"friday-backup-{today()}.db", media_type="application/octet-stream",
                            background=BackgroundTask(lambda: path.unlink(missing_ok=True)))

    return api

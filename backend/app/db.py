import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, ForeignKey, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

DEFAULT_URL = f"sqlite:///{Path(__file__).resolve().parent.parent / 'data' / 'portal.db'}"


def utcnow() -> datetime:
    # SQLite drops timezone info, so store naive UTC everywhere.
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class Search(Base):
    __tablename__ = "saved_searches"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    filters: Mapped[dict] = mapped_column(JSON)
    interval_hours: Mapped[int] = mapped_column(default=0)  # 0 = manual only
    last_run_at: Mapped[datetime | None]


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(unique=True)  # "<site>:<site job id or url>"
    site: Mapped[str]
    title: Mapped[str]
    company: Mapped[str]
    location: Mapped[str]
    url: Mapped[str]
    description: Mapped[str]
    job_type: Mapped[str]  # comma separated, "" when the site does not say
    is_remote: Mapped[bool]
    salary_min: Mapped[float | None]  # annualised
    salary_max: Mapped[float | None]
    currency: Mapped[str]
    visa: Mapped[str]  # yes | no | unknown
    date_posted: Mapped[str]  # ISO date or ""
    status: Mapped[str] = mapped_column(default="new")
    first_seen_at: Mapped[datetime] = mapped_column(default=utcnow)


class Match(Base):
    __tablename__ = "matches"
    search_id: Mapped[int] = mapped_column(
        ForeignKey("saved_searches.id", ondelete="CASCADE"), primary_key=True
    )
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)


class Run(Base):
    __tablename__ = "search_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    search_id: Mapped[int] = mapped_column(ForeignKey("saved_searches.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None]
    found: Mapped[int] = mapped_column(default=0)
    added: Mapped[int] = mapped_column(default=0)
    messages: Mapped[list] = mapped_column(JSON, default=list)


class AIScore(Base):
    __tablename__ = "ai_scores"
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    profile_hash: Mapped[str]  # a score is ignored once the profile changes
    score: Mapped[int]
    reason: Mapped[str]


class Company(Base):
    __tablename__ = "companies"
    slug: Mapped[str] = mapped_column(primary_key=True)
    title: Mapped[str]
    website: Mapped[str]
    careers_url: Mapped[str]
    region: Mapped[str]
    remote_policy: Mapped[str]
    size: Mapped[str]
    technologies: Mapped[list] = mapped_column(JSON)
    board: Mapped[str] = mapped_column(default="")  # "greenhouse:acme" once found
    following: Mapped[bool] = mapped_column(default=False)
    checked_at: Mapped[datetime | None]
    result: Mapped[str] = mapped_column(default="")


class PendingAlert(Base):
    __tablename__ = "pending_alerts"
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)


class Approval(Base):
    """Something the assistant is holding until you decide."""
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # question | delete_search | send_email
    text: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(default="pending")  # pending | approved | rejected
    answer: Mapped[str] = mapped_column(default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class SettingsRow(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    data: Mapped[dict] = mapped_column(JSON)


class Memory(Base):
    __tablename__ = "memories"
    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Briefing(Base):
    __tablename__ = "briefings"
    day: Mapped[str] = mapped_column(primary_key=True)  # local date
    text: Mapped[str]
    delivery: Mapped[str] = mapped_column(default="")


class Applicant(Base):
    __tablename__ = "applicant"
    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    data: Mapped[dict] = mapped_column(JSON)


class Application(Base):
    __tablename__ = "applications"
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(default="draft")  # draft | filled | submitted
    cover_letter: Mapped[str] = mapped_column(default="")
    questions: Mapped[list] = mapped_column(JSON, default=list)
    filled: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class MailAccount(Base):
    """The connected Gmail account. Its refresh token is encrypted for this Windows user (DPAPI)."""
    __tablename__ = "mail_account"
    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    address: Mapped[str]
    token: Mapped[str]  # base64 of the encrypted refresh token
    connected_at: Mapped[datetime] = mapped_column(default=utcnow)
    synced_at: Mapped[datetime | None]


class Email(Base):
    __tablename__ = "emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    gmail_id: Mapped[str] = mapped_column(unique=True)
    thread_id: Mapped[str]
    message_id: Mapped[str]  # the Message-ID header, for replies
    references: Mapped[str] = mapped_column(default="")
    sender: Mapped[str]
    reply_to: Mapped[str] = mapped_column(default="")
    subject: Mapped[str]
    body: Mapped[str]
    received_at: Mapped[datetime]
    category: Mapped[str] = mapped_column(default="unsorted")  # recruiter | client | interview | other | unsorted
    summary: Mapped[str] = mapped_column(default="")
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(default="new")  # new | done


class SentMail(Base):
    """Everything sent from the portal, for the activity log."""
    __tablename__ = "sent_mail"
    id: Mapped[int] = mapped_column(primary_key=True)
    email_id: Mapped[int | None]
    to: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    gmail_id: Mapped[str]
    sent_at: Mapped[datetime] = mapped_column(default=utcnow)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str]
    due: Mapped[str] = mapped_column(default="")  # local "YYYY-MM-DD" or "YYYY-MM-DDTHH:MM", "" for none
    notes: Mapped[str] = mapped_column(default="")
    done: Mapped[bool] = mapped_column(default=False)
    reminded: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Lead(Base):
    """A freelance client or project, from first contact to payment."""
    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    client: Mapped[str]
    title: Mapped[str] = mapped_column(default="")
    platform: Mapped[str] = mapped_column(default="")
    url: Mapped[str] = mapped_column(default="")
    stage: Mapped[str] = mapped_column(default="lead")  # lead | proposal | won | paid | lost
    value: Mapped[float | None]
    currency: Mapped[str] = mapped_column(default="USD")
    follow_up: Mapped[str] = mapped_column(default="")  # local "YYYY-MM-DD"
    notes: Mapped[str] = mapped_column(default="")
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Entry(Base):
    """One amount of money in or out."""
    __tablename__ = "money_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str]  # income | expense
    amount: Mapped[float]
    currency: Mapped[str] = mapped_column(default="USD")
    who: Mapped[str] = mapped_column(default="")  # client or shop
    note: Mapped[str] = mapped_column(default="")
    day: Mapped[str]  # local "YYYY-MM-DD"
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class AppLock(Base):
    """The optional PIN that locks the portal: a salted scrypt hash, never the PIN."""
    __tablename__ = "app_lock"
    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    salt: Mapped[str]
    hash: Mapped[str]


class Doc(Base):
    """A document you gave the assistant to answer questions from."""
    __tablename__ = "documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    text: Mapped[str]
    added_at: Mapped[datetime] = mapped_column(default=utcnow)


class TailoredCV(Base):
    __tablename__ = "tailored_cvs"
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True)
    text: Mapped[str]
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)


class Alerted(Base):
    """Things already pushed to Telegram, so each is sent once."""
    __tablename__ = "alerted"
    kind: Mapped[str] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(primary_key=True)


class ProfileRow(Base):
    __tablename__ = "profile"
    id: Mapped[int] = mapped_column(primary_key=True)  # always 1: single user
    data: Mapped[dict] = mapped_column(JSON)


def make_session_factory(url: str | None = None):
    url = url or os.environ.get("PORTAL_DB_URL", DEFAULT_URL)
    if url == DEFAULT_URL:
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)

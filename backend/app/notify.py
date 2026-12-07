import json
import logging
import os
import urllib.error
import urllib.request

from sqlalchemy import delete, select

from .db import Job, PendingAlert, ProfileRow
from .pipeline.score import fit
from .profile.models import Profile

log = logging.getLogger(__name__)
MAX_LISTED = 10


class NotifyError(RuntimeError):
    """Message is safe to show and log: it never contains the bot token."""


def configured() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def min_score() -> int:
    try:
        return int(os.environ.get("PORTAL_ALERT_MIN_SCORE", "50"))
    except ValueError:
        return 50


def send(text: str) -> None:
    if not configured():
        raise NotifyError("Telegram is not set up.")
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
        data=json.dumps(
            {"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:4096], "disable_web_page_preview": True}
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        urllib.request.urlopen(request, timeout=20).close()
    except urllib.error.HTTPError as exc:
        raise NotifyError(f"Telegram refused the message ({exc.code}). Check the token and chat id.") from None
    except (OSError, ValueError):
        raise NotifyError("Could not reach Telegram.") from None


def message(search_name: str, jobs: list[tuple[Job, int | None]]) -> str:
    lines = [f"{len(jobs)} new job(s) for “{search_name}”"]
    for job, score in jobs[:MAX_LISTED]:
        fit_text = f"{score}% fit · " if score is not None else ""
        where = " · ".join(v for v in (job.company, job.location) if v)
        lines.append(f"\n{fit_text}{job.title[:150]}\n{where[:150]}\n{job.url}")
    if len(jobs) > MAX_LISTED:
        lines.append(f"\n…and {len(jobs) - MAX_LISTED} more in the portal.")
    return "\n".join(lines)


def send_pending(session, search_name: str) -> str | None:
    """Alert for queued jobs. Returns a problem to show, and keeps the queue so it retries."""
    if not configured():
        return None
    jobs = session.scalars(select(Job).join(PendingAlert, PendingAlert.job_id == Job.id)).all()
    if not jobs:
        return None
    row = session.get(ProfileRow, 1)
    profile = Profile(**row.data) if row else None
    scored = [(j, fit(j.title, j.description, profile)[0] if profile else None) for j in jobs]
    if profile:
        scored = sorted((s for s in scored if s[1] >= min_score()), key=lambda s: -s[1])
    if scored:
        try:
            send(message(search_name, scored))
        except NotifyError as exc:
            log.warning("alert not sent: %s", exc)
            return f"alert not sent, will retry: {exc}"
    session.execute(delete(PendingAlert).where(PendingAlert.job_id.in_([j.id for j in jobs])))
    return None

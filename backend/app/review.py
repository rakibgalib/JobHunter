"""Looking back (daily and weekly review) and pushing what cannot wait."""
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select

from . import notify, organizer
from .db import Alerted, Email, Entry, Job, utcnow

log = logging.getLogger(__name__)


def build(session, days: int = 7) -> str:
    since = utcnow() - timedelta(days=days)
    first = (datetime.now() - timedelta(days=days)).date().isoformat()
    label = "today" if days == 1 else f"the last {days} days"
    lines = [f"Review of {label}."]
    fresh = session.scalar(select(func.count()).select_from(Job).where(Job.first_seen_at >= since))
    lines.append(f"{fresh} new job{'' if fresh == 1 else 's'} found.")
    by_status = dict(session.execute(select(Job.status, func.count()).where(Job.status.in_(("applied", "interview", "offer"))).group_by(Job.status)).all())
    if by_status:
        lines.append("Tracker now: " + ", ".join(f"{n} {s}" for s, n in by_status.items()) + ".")
    mail = dict(session.execute(select(Email.category, func.count()).where(Email.received_at >= since).group_by(Email.category)).all())
    if mail:
        lines.append("Email received: " + ", ".join(f"{n} {c}" for c, n in mail.items()) + ".")
    open_tasks = organizer.list_tasks(session)
    late = organizer.due_tasks(session)
    lines.append(f"{len(open_tasks)} open task{'' if len(open_tasks) == 1 else 's'}, {len(late)} due or overdue.")
    leads = organizer.list_leads(session)
    if leads:
        counts: dict[str, int] = {}
        for lead in leads:
            counts[lead.stage] = counts.get(lead.stage, 0) + 1
        lines.append("Freelance leads: " + ", ".join(f"{n} {s}" for s, n in counts.items()) + ".")
    money = organizer.money_summary_range(session, first)
    for currency, t in money.items():
        lines.append(f"Money in {currency}: earned {t['income']:,.2f}, spent {t['expense']:,.2f}, net {t['net']:,.2f}.")
    return "\n".join(lines)


def _once(session, kind: str, key: str, text: str) -> bool:
    if session.get(Alerted, (kind, key)):
        return False
    try:
        notify.send(text)
    except notify.NotifyError as exc:
        log.warning("alert not sent: %s", exc)
        return False
    session.add(Alerted(kind=kind, key=key))
    session.commit()
    return True


def push_urgent(sessions) -> int:
    """Telegram, once each: new interview or client email, and a lead that is due for a follow-up."""
    if not notify.configured():
        return 0
    sent = 0
    with sessions() as session:
        mail = session.scalars(select(Email).where(Email.status == "new", Email.category.in_(("interview", "client"))))
        for email in mail:
            label = "Interview email" if email.category == "interview" else "Client email"
            sent += _once(session, "email", str(email.id), f"{label}: {email.subject[:120]}\nFrom {email.sender[:100]}\n{email.summary[:300]}")
        for lead in organizer.leads_to_follow_up(session):
            sent += _once(session, "lead", f"{lead.id}:{lead.follow_up}", f"Time to follow up with {lead.client}" + (f" about {lead.title}" if lead.title else ""))
    return sent

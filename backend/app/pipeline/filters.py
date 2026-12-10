import re
from datetime import date, timedelta

from ..schemas import Filters


def _contains(text: str, keyword: str) -> bool:
    # whole word match, so "java" does not match "javascript"
    return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", text, re.I) is not None


def passes(job: dict, f: Filters, today: date | None = None, include_parttime: bool = True) -> bool:
    """include_parttime is the Settings switch. A search that ticks part-time itself keeps them."""
    text = f"{job['title']}\n{job['description']}"
    if job["company"].lower() in {c.lower() for c in f.exclude_companies}:
        return False
    if any(_contains(text, k) for k in f.exclude_keywords):
        return False
    if f.include_keywords and not any(_contains(text, k) for k in f.include_keywords):
        return False
    # a job with no stated type is kept: many sites simply do not say
    if f.job_types and job["job_type"] and not set(job["job_type"].split(",")) & set(f.job_types):
        return False
    if not include_parttime and "parttime" not in f.job_types and set(job["job_type"].split(",")) == {"parttime"}:
        return False  # only part-time; "fulltime,parttime" is kept
    if f.remote_only and not job["is_remote"]:
        return False
    if f.visa == "sponsors" and job["visa"] != "yes":
        return False
    if f.visa == "open" and job["visa"] == "no":
        return False

    top = job["salary_max"] or job["salary_min"]
    if top is None:
        if f.hide_no_salary:
            return False
    elif f.min_salary and job["currency"].upper() == f.salary_currency.upper() and top < f.min_salary:
        return False

    if f.hours_old and job["date_posted"]:
        # sites give dates, not times, so allow one extra day
        oldest = (today or date.today()) - timedelta(days=f.hours_old // 24 + 1)
        if job["date_posted"] < oldest.isoformat():
            return False
    return True

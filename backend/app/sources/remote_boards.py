"""Remotive and Remote OK: boards of remote jobs with public JSON feeds.

Their terms ask for a link back to the advert and a mention of the source, which the portal does:
every row keeps the board's own URL and its name in the Site tag. Remotive's feed lags 24 hours.
"""
import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from ..schemas import Filters

AGENT = "Mozilla/5.0 (personal assistant)"
TAG = re.compile(r"<[^>]+>")
JOB_TYPES = {"full_time": "fulltime", "part_time": "parttime", "contract": "contract",
             "freelance": "contract", "internship": "internship"}


class RemoteBoardError(Exception):
    pass


def _get(url: str):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read(8_000_000))
    except urllib.error.HTTPError as exc:
        raise RemoteBoardError("slowing us down, try later" if exc.code == 429 else f"error {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise RemoteBoardError(f"no answer ({exc})") from None


def _text(value) -> str:
    return " ".join(html.unescape(TAG.sub(" ", str(value or ""))).split())


class _Remotive:
    def search(self, f: Filters, term: str, get=None, pause=None) -> list[dict]:
        data = (get or _get)(f"https://remotive.com/api/remote-jobs?search={urllib.parse.quote(term)}&limit={f.results_wanted}")
        rows = []
        for job in (data.get("jobs") or [])[: f.results_wanted]:
            rows.append({
                "id": str(job.get("id") or ""), "site": "remotive", "title": _text(job.get("title")),
                "company": _text(job.get("company_name")),
                "location": _text(job.get("candidate_required_location")) or "Remote",
                "job_url": str(job.get("url") or ""), "description": _text(job.get("description"))[:20000],
                "job_type": JOB_TYPES.get(str(job.get("job_type") or "")), "is_remote": True,
                "date_posted": str(job.get("publication_date") or "")[:10],
            })
        return rows


class _RemoteOK:
    """One feed of the latest jobs; the search term is matched here."""

    def search(self, f: Filters, term: str, get=None, pause=None) -> list[dict]:
        data = (get or _get)("https://remoteok.com/api")
        words = term.lower().split()
        rows = []
        for job in data if isinstance(data, list) else []:
            if not isinstance(job, dict) or "position" not in job:  # the first item is the legal notice
                continue
            haystack = " ".join([str(job.get("position", "")), " ".join(job.get("tags") or []), str(job.get("company", ""))]).lower()
            if not all(w in haystack for w in words):
                continue
            low, high = job.get("salary_min"), job.get("salary_max")
            rows.append({
                "id": str(job.get("id") or ""), "site": "remoteok", "title": _text(job.get("position")),
                "company": _text(job.get("company")), "location": _text(job.get("location")) or "Remote",
                "job_url": str(job.get("url") or ""), "description": _text(job.get("description"))[:20000],
                "is_remote": True, "date_posted": str(job.get("date") or "")[:10],
                "min_amount": low or None, "max_amount": high or None, "interval": "yearly", "currency": "USD",
            })
            if len(rows) >= f.results_wanted:
                break
        return rows


remotive, remoteok = _Remotive(), _RemoteOK()

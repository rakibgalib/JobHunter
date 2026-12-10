"""Jooble's official REST API: https://help.jooble.org (REST API documentation).

Each country site (my.jooble.org, sg.jooble.org...) issues its own key, so keys are saved
as JOOBLE_KEYS="my:KEY,sg:KEY". The free plan allows 100 requests a day per key.
Results carry a short snippet, not the whole advert.
"""
import html
import json
import os
import re
import urllib.error
import urllib.request

from ..schemas import Filters

# JobSpy-style country names to Jooble's country sites; "" is jooble.org (USA)
DOMAINS = {
    "usa": "", "us": "", "united states": "", "uk": "uk", "united kingdom": "uk", "canada": "ca",
    "malaysia": "my", "singapore": "sg", "indonesia": "id", "thailand": "th", "vietnam": "vn",
    "philippines": "ph", "india": "in", "bangladesh": "bd", "pakistan": "pk", "australia": "au",
    "germany": "de", "netherlands": "nl", "france": "fr", "spain": "es", "italy": "it", "portugal": "pt",
    "belgium": "be", "austria": "at", "ireland": "ie", "poland": "pl", "czech republic": "cz",
    "sweden": "se", "denmark": "dk", "finland": "fi", "hungary": "hu", "romania": "ro", "greece": "gr",
    "bulgaria": "bg", "croatia": "hr", "slovakia": "sk", "slovenia": "si", "luxembourg": "lu",
    "united arab emirates": "ae", "uae": "ae", "qatar": "qa", "saudi arabia": "sa",
}
JOB_TYPES = {"full-time": "fulltime", "part-time": "parttime", "contract": "contract",
             "internship": "internship", "temporary": "temporary"}
TAG = re.compile(r"<[^>]+>")


class JoobleError(Exception):
    pass


def keys() -> dict[str, str]:
    out = {}
    for pair in re.split(r"[,\s]+", os.environ.get("JOOBLE_KEYS", "").strip()):
        code, _, key = pair.partition(":")
        if key:
            out[code.strip().lower()] = key.strip()
    return out


def _post(url: str, body: dict) -> dict:
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read(5_000_000))
    except urllib.error.HTTPError as exc:
        reason = {403: "key refused", 429: "today's limit of requests is used up"}.get(exc.code, f"error {exc.code}")
        raise JoobleError(reason) from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise JoobleError(f"no answer ({exc})") from None


def _text(value) -> str:
    return " ".join(html.unescape(TAG.sub(" ", str(value or ""))).split())


def search(f: Filters, term: str, post=None, pause=None) -> list[dict]:
    """One search term. Returns rows shaped like JobSpy's, so the pipeline treats them alike."""
    post = post or _post
    country = f.country.strip().lower()
    if country not in DOMAINS:
        raise JoobleError(f"skipped, it does not cover {f.country}")
    code = DOMAINS[country] or "us"
    key = keys().get(code)
    if not key:
        raise JoobleError(f"skipped, add a key from {code}.jooble.org on the Settings page")
    host = f"{DOMAINS[country]}.jooble.org" if DOMAINS[country] else "jooble.org"
    body = {
        "keywords": term,
        "location": f.location or f.country,
        "page": 1,
        "ResultOnPage": f.results_wanted,
    }
    data = post(f"https://{host}/api/{key}", body)
    rows = []
    for job in (data.get("jobs") or [])[: f.results_wanted]:
        if not isinstance(job, dict):
            continue
        rows.append({
            "id": str(job.get("id") or ""),
            "site": "jooble",
            "title": _text(job.get("title")),
            "company": _text(job.get("company")),
            "location": _text(job.get("location")),
            "job_url": str(job.get("link") or ""),
            "description": _text(job.get("snippet")),
            "job_type": JOB_TYPES.get(str(job.get("type") or "").strip().lower()),
            "date_posted": str(job.get("updated") or "")[:10],
        })
    return rows

"""Relocate.me: a board of jobs that come with relocation and visa support.

It has no API or feed. Listing pages (/international-jobs/<role>) are allowed by its
robots.txt, and each job page carries schema.org JobPosting data, which is read here.
Requests are spaced out, one at a time.
"""
import html
import json
import re
import urllib.error
import urllib.request

from ..schemas import Filters

BASE = "https://relocate.me"
AGENT = "Mozilla/5.0 (personal job search assistant)"
MAX_PAGES = 5
CARD = re.compile(r'<div class="job-card">(.*?)</li>', re.S)
FACT = re.compile(r'<p class="job-card__fact">.*?</svg>\s*(.*?)\s*</p>', re.S)
LINK = re.compile(r'<a href="(/[^"#?]+-\d+)"')
LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
TAG = re.compile(r"<[^>]+>")
TYPES = {"FULL_TIME": "fulltime", "PART_TIME": "parttime", "CONTRACTOR": "contract",
         "INTERN": "internship", "TEMPORARY": "temporary"}
# the board exists for this, so say it once in the text the visa check reads;
# an advert that itself refuses sponsorship still counts as "no"
NOTE = "Listed on Relocate.me, a board of jobs with relocation support and visa sponsorship."
ANYWHERE = {"", "any", "anywhere", "worldwide", "international", "remote"}


class RelocateError(Exception):
    pass


def _get(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read(3_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ""
        raise RelocateError(f"error {exc.code}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RelocateError(f"no answer ({exc})") from None


def _text(value) -> str:
    return " ".join(html.unescape(TAG.sub(" ", str(value or ""))).split())


def role_slug(term: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", term.lower()).strip("-")


def cards(page: str) -> list[tuple[str, str]]:
    """(link, country) for each job on a listing page."""
    out = []
    for card in CARD.findall(page):
        link = LINK.search(card)
        facts = [_text(f) for f in FACT.findall(card)]
        if link:
            out.append((link.group(1), facts[0] if facts else ""))
    return out


def posting(page: str, url: str) -> dict | None:
    """The JobPosting data of a job page, as a JobSpy-style row."""
    for block in LD.findall(page):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("@type") != "JobPosting":
            continue
        place = (data.get("jobLocation") or {})
        place = place[0] if isinstance(place, list) and place else place
        address = place.get("address", {}) if isinstance(place, dict) else {}
        company = data.get("hiringOrganization") or {}
        kind = data.get("employmentType")
        kind = kind[0] if isinstance(kind, list) and kind else kind
        return {
            "id": url.rsplit("-", 1)[-1],
            "site": "relocate_me",
            "title": _text(data.get("title")),
            "company": _text(company.get("name") if isinstance(company, dict) else company),
            "location": ", ".join(_text(address.get(k)) for k in ("addressLocality", "addressCountry") if address.get(k)),
            "job_url": url,
            "description": f"{_text(data.get('description'))}\n\n{NOTE}",
            "job_type": TYPES.get(str(kind or "")),
            "date_posted": str(data.get("datePosted") or "")[:10],
            "is_remote": "remote" in url.lower(),
        }
    return None


def search(f: Filters, term: str, get=None, pause=lambda: None) -> list[dict]:
    get = get or _get
    wanted = f.country.strip().lower()
    rows: list[dict] = []
    for number in range(1, MAX_PAGES + 1):
        listing = get(f"{BASE}/international-jobs/{role_slug(term)}" + (f"?page={number}" if number > 1 else ""))
        found = cards(listing)
        if not found:
            break
        for link, country in found:
            if len(rows) >= f.results_wanted:
                return rows
            if wanted not in ANYWHERE and country.strip().lower() != wanted and not f.remote_only:
                continue  # skip early, so no request is made for it
            pause()
            row = posting(get(BASE + link), BASE + link)
            if row:
                rows.append(row)
        pause()
    return rows

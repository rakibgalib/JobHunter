import os
import random
import time

from jobspy import scrape_jobs
from jobspy.model import Country

from ..schemas import Filters
from . import jooble_source, relocate_source, remote_boards

SINGLE_COUNTRY = {
    "zip_recruiter": {"usa", "canada"},
    "naukri": {"india"},
    "hellowork": {"france"},
    "bdjobs": {"bangladesh"},
}
# these pick their website from the country, so they need one JobSpy knows.
# "seek" also searches JobStreet (Malaysia, Singapore, Indonesia, Philippines) and JobsDB (Thailand, Hong Kong).
NEEDS_COUNTRY = {"indeed", "glassdoor", "seek"}
# their search results carry no advert text, which the visa and keyword filters read
NO_DESCRIPTION = {"linkedin", "glassdoor", "bdjobs", "naukri", "bayt", "seek", "hellowork"}


# a site that answered 429 is left alone for this long; asking again only extends the block
BLOCK_COOLDOWN = 3600
_blocked: dict[str, float] = {}


def _proxies() -> list[str] | None:
    """JOBSPY_PROXIES: comma-separated, e.g. user:pass@host:port, rotated by JobSpy. Empty means none."""
    found = [p.strip() for p in os.environ.get("JOBSPY_PROXIES", "").split(",") if p.strip()]
    return found or None


OWN_SITES = ('jooble', 'relocate_me', 'remotive', 'remoteok')


def _country(name: str) -> Country | None:
    try:
        return Country(name)
    except ValueError:
        return None


def _own(site: str, f: Filters, fetch, pause, report) -> tuple[list[dict], list[str]]:
    """Sites JobSpy does not cover, with their own module in this package."""
    module, error = {
        "jooble": (jooble_source, jooble_source.JoobleError),
        "relocate_me": (relocate_source, relocate_source.RelocateError),
        "remotive": (remote_boards.remotive, remote_boards.RemoteBoardError),
        "remoteok": (remote_boards.remoteok, remote_boards.RemoteBoardError),
    }[site]
    rows: list[dict] = []
    report(site, "searching")
    for term in f.search_terms:  # job types are filtered locally, to spend fewer requests
        try:
            rows += module.search(f, term, fetch, lambda: pause(random.uniform(1, 2)))
        except error as exc:
            report(site, "skipped" if str(exc).startswith("skipped") else "failed")
            return rows, [f"{site}: {exc}"]
        pause(random.uniform(1, 2))
    report(site, "done")
    return rows, []


def search(f: Filters, scrape=scrape_jobs, pause=time.sleep, report=lambda site, state: None, fetch=None):
    """Return (rows, messages). One failing site never stops the others.
    fetch replaces the network call of the sites in _own, for tests."""
    rows: list[dict] = []
    messages: list[str] = []
    country = _country(f.country)
    needs_text = f.visa != "any" or bool(f.include_keywords or f.exclude_keywords)
    for site in f.sites:
        report(site, "waiting")
    for site in f.sites:
        if site in OWN_SITES:
            found, problems = _own(site, f, fetch, pause, report)
            rows += found
            messages += problems
            continue
        left = _blocked.get(site, 0) - time.monotonic()
        if left > 0:
            messages.append(f"{site}: skipped, blocked it with 429; trying again in {int(left // 60) + 1} min")
            report(site, "skipped")
            continue
        allowed = SINGLE_COUNTRY.get(site)
        if (allowed and f.country.strip().lower() not in allowed) or (site in NEEDS_COUNTRY and country is None):
            messages.append(f"{site}: skipped, it does not cover {f.country}")
            report(site, "skipped")
            continue
        failed = False
        report(site, "searching")
        for term in f.search_terms:
            for job_type in f.job_types or [None]:
                if failed:
                    break
                try:
                    frame = scrape(
                        site_name=site,
                        search_term=term,
                        location=f.location or (f.country if site == "linkedin" else None),
                        distance=f.distance,
                        job_type=job_type,
                        is_remote=f.remote_only,
                        hours_old=f.hours_old,
                        results_wanted=f.results_wanted,
                        # JobSpy rejects the whole search for a country it does not know,
                        # even on sites that ignore it, such as bdjobs for Bangladesh
                        country_indeed=country or Country.USA,
                        # one extra request per job, so only when a filter needs the text
                        fetch_description=needs_text and site in NO_DESCRIPTION,
                        proxies=_proxies(),
                        verbose=0,
                    )
                except Exception as exc:  # scrapers raise many unrelated types
                    messages.append(f"{site}: {exc}")
                    _note_block(site, str(exc))
                    failed = True
                    continue
                warnings = [str(w) for w in _flatten(frame.attrs.get("warnings"))]
                errors = [str(e) for e in _flatten(frame.attrs.get("errors"))]
                messages += [f"{site}: {m}" for m in errors + warnings]
                failed = bool(errors)  # back off from a site that is blocking
                for m in errors:
                    _note_block(site, str(m))
                for row in frame.to_dict("records"):
                    # trust the site's own filter only when it did not say it ignored it
                    if f.remote_only and not any("is_remote" in w for w in warnings):
                        row["is_remote"] = True
                    if job_type and not any("job_type" in w for w in warnings):
                        if not isinstance(row.get("job_type"), str):
                            row["job_type"] = job_type
                    rows.append(row)
                pause(random.uniform(2, 5))
        report(site, "failed" if failed else "done")
    return rows, list(dict.fromkeys(messages))


def _note_block(site: str, text: str) -> None:
    if "429" in text:
        _blocked[site] = time.monotonic() + BLOCK_COOLDOWN


def _flatten(value) -> list:
    if not value:
        return []
    if isinstance(value, dict):
        return [item for entry in value.values() for item in _flatten(entry)]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]

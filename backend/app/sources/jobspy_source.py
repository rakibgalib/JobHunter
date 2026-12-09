import random
import time

from jobspy import scrape_jobs

from ..schemas import Filters

SINGLE_COUNTRY = {
    "zip_recruiter": {"usa", "canada"},
    "naukri": {"india"},
    "hellowork": {"france"},
    "bdjobs": {"bangladesh"},
}


def search(f: Filters, scrape=scrape_jobs, pause=time.sleep, report=lambda site, state: None):
    """Return (rows, messages). One failing site never stops the others."""
    rows: list[dict] = []
    messages: list[str] = []
    for site in f.sites:
        report(site, "waiting")
    for site in f.sites:
        allowed = SINGLE_COUNTRY.get(site)
        if allowed and f.country.lower() not in allowed:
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
                        country_indeed=f.country,
                        verbose=0,
                    )
                except Exception as exc:  # scrapers raise many unrelated types
                    messages.append(f"{site}: {exc}")
                    failed = True
                    continue
                warnings = [str(w) for w in _flatten(frame.attrs.get("warnings"))]
                errors = [str(e) for e in _flatten(frame.attrs.get("errors"))]
                messages += [f"{site}: {m}" for m in errors + warnings]
                failed = bool(errors)  # back off from a site that is blocking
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


def _flatten(value) -> list:
    if not value:
        return []
    if isinstance(value, dict):
        return [item for entry in value.values() for item in _flatten(entry)]
    if isinstance(value, (list, tuple)):
        return list(value)
    return [value]

import re
from datetime import date

ANNUAL_FACTOR = {"yearly": 1, "monthly": 12, "weekly": 52, "daily": 260, "hourly": 2080}

# "visa" here means the employer arranges your work permit or visa, by whatever local name
PERMIT = (r"(work|working) (permit|pass|visa)s?|employment pass(es)?|visas?|blue card|"
          r"kitas|lmia|h-?1b|skilled worker visa|immigration")
LOCALS = r"(malaysians?|singaporeans?|indonesians?|thais?|canadians?|americans?|citizens?|permanent residents?|PRs?|locals?)"
VISA_NO = re.compile(
    r"(no|not|unable to|cannot|can't|won't|will not|do(es)? not)\s+([\w'’]+\s+){0,3}"
    r"(sponsor|sponsorship|visa)|without (visa )?sponsorship|"
    rf"\b{LOCALS}\s+only\b|\bonly\s+(open\s+to\s+)?{LOCALS}\b|"
    r"must (be|have|hold) ([\w'’]+\s+){0,3}(citizen|permanent resident|right to work|work authori[sz]ation)|"
    r"(current|existing|valid) right to work|"
    rf"\b(sponsorship|{PERMIT})\s+([\w'’]+\s+){{0,3}}(is|are)\s+(not|unavailable)\b",
    re.I,
)
VISA_YES = re.compile(
    r"visa sponsorship|sponsor(s|ing)? (your |a |work )?visas?|relocation (package|support|assistance|provided)|"
    rf"\b(help|assist|support|sponsor|provide|arrange|handle|cover)\w*\s+([\w'’]+\s+){{0,4}}({PERMIT})\b|"
    rf"\b(we|the company|the employer|employer)\s+(will\s+)?(apply|process)\w*\s+([\w'’]+\s+){{0,3}}({PERMIT})\b|"
    rf"\b({PERMIT})\s+([\w'’]+\s+){{0,2}}(support|assistance|sponsorship|provided|arranged|application support)\b|"
    r"\b(open to|welcome)\s+(foreigners|foreign (candidates|applicants|nationals)|expats|international (candidates|applicants))|"
    r"\b(foreigners|expats|international (candidates|applicants))\s+(are\s+)?(welcome|encouraged to apply)|"
    r"highly skilled migrant|kennis ?migrant|recogni[sz]ed sponsor",
    re.I,
)


def _value(row: dict, name: str):
    value = row.get(name)
    # pandas marks missing cells with NaN, which is the only value unequal to itself
    if value is None or (isinstance(value, float) and value != value):
        return None
    return value


def visa_flag(text: str) -> str:
    if VISA_NO.search(text):
        return "no"
    if VISA_YES.search(text):
        return "yes"
    return "unknown"


def normalize(row: dict) -> dict | None:
    """Turn one JobSpy row into Job columns. Returns None if it is unusable."""
    title, url = _value(row, "title"), _value(row, "job_url")
    if not title or not url:
        return None
    site = str(_value(row, "site") or "unknown")
    location = str(_value(row, "location") or "")
    description = str(_value(row, "description") or "")
    posted = _value(row, "date_posted")
    factor = ANNUAL_FACTOR.get(str(_value(row, "interval") or ""))
    low, high = _value(row, "min_amount"), _value(row, "max_amount")
    remote_text = f"{title} {location} {_value(row, 'work_from_home_type') or ''}"
    return {
        "key": f"{site}:{_value(row, 'id') or url}",
        "site": site,
        "title": str(title).strip(),
        "company": str(_value(row, "company") or "").strip(),
        "location": location,
        "url": str(url),
        "description": description,
        "job_type": str(_value(row, "job_type") or "").replace(" ", ""),
        "is_remote": bool(_value(row, "is_remote")) or "remote" in remote_text.lower(),
        "salary_min": float(low) * factor if low is not None and factor else None,
        "salary_max": float(high) * factor if high is not None and factor else None,
        "currency": str(_value(row, "currency") or ""),
        "visa": visa_flag(description),
        "date_posted": posted.isoformat()[:10] if isinstance(posted, date) else str(posted or "")[:10],
    }

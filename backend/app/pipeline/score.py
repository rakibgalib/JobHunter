"""Free fit score, computed when jobs are listed so it always follows the current profile."""

import re

from rapidfuzz import fuzz

from ..profile.models import Profile

# words that say little about the kind of work, so they count for less
GENERIC = {"developer", "engineer", "senior", "junior", "lead", "specialist", "manager", "analyst", "intern"}
FULL_SKILL_MATCH = 5  # this many of your skills in one advert earns full skill points


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#.]+", text.lower().replace("-", " "))) - {"and", "of", "the"}


def _title_match(job_title: str, wanted: list[str]) -> float:
    have = _words(job_title)
    best = 0.0
    for title in wanted:
        words = _words(title)
        total = sum(0.3 if w in GENERIC else 1 for w in words)
        if not total:
            continue
        hit = sum(
            0.3 if w in GENERIC else 1
            for w in words
            if any(w == h or fuzz.ratio(w, h) >= 90 for h in have)
        )
        best = max(best, hit / total)
    return best


def _mentions(text: str, skill: str) -> bool:
    return re.search(rf"(?<![\w.]){re.escape(skill)}(?![\w+#])", text, re.I) is not None


def fit(title: str, description: str, profile: Profile) -> tuple[int, str]:
    wanted = [r.title for r in profile.roles] + profile.past_titles
    title_score = _title_match(title, wanted)
    matched = [s for s in profile.skills if s and _mentions(f"{title}\n{description}", s)]
    skill_score = min(len(matched) / FULL_SKILL_MATCH, 1)
    shown = ", ".join(matched[:6]) or "none"
    if not description:
        # nothing to judge skills by, so cap the score below a well described match
        return round(70 * max(title_score, skill_score)), f"No description, judged on title. Skills seen: {shown}"
    return round(50 * title_score + 50 * skill_score), f"Your skills in this advert: {shown}"

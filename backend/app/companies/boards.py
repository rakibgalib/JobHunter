"""Openings from the public job board APIs of Greenhouse, Lever and Ashby."""

import html
import ipaddress
import json
import re
import socket
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlsplit

TOKEN = r"([A-Za-z0-9][A-Za-z0-9_.%-]*)"
PATTERNS = [
    ("greenhouse", rf"greenhouse\.io/embed/job_board(?:/js)?\?for={TOKEN}"),
    ("greenhouse", rf"(?:job-boards|boards)\.greenhouse\.io/(?!embed\b){TOKEN}"),
    ("lever", rf"jobs\.lever\.co/{TOKEN}"),
    ("ashby", rf"jobs\.ashbyhq\.com/{TOKEN}"),
]
API = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}",
}


def find_board(text: str) -> str:
    """'greenhouse:acme' if the text contains a board link, else ''."""
    for kind, pattern in PATTERNS:
        match = re.search(pattern, text)
        if match:
            return f"{kind}:{match.group(1).rstrip('.')}"
    return ""


def _check_public(url: str) -> None:
    # careers links come from a community list, so never let one reach this machine or network
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    for info in socket.getaddrinfo(parts.hostname, None):
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise ValueError("address is not public")


class _PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        _check_public(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def _get(url: str, limit: int) -> tuple[str, str]:
    _check_public(url)
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (job-portal)"})
    with urllib.request.build_opener(_PublicRedirects).open(request, timeout=20) as response:
        return response.geturl(), response.read(limit).decode("utf-8", "replace")


def discover(careers_url: str) -> str:
    """Board named by the careers link itself, or linked from that page."""
    direct = find_board(careers_url)
    if direct or not careers_url:
        return direct
    final_url, page = _get(careers_url, 2_000_000)
    return find_board(final_url) or find_board(page)


def _plain(markup: str) -> str:
    text = html.unescape(markup or "")
    text = re.sub(r"</(p|li|h\d|div)>|<br\s*/?>", "\n", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def _row(kind, job_id, title, company, location, url, description, remote, posted, job_type=""):
    # same shape as a JobSpy row, so normalize() handles both
    return {
        "site": kind, "id": str(job_id), "title": title, "company": company, "location": location or "",
        "job_url": url, "description": description, "is_remote": remote, "date_posted": posted[:10],
        "job_type": job_type,
    }


def _job_type(text: str) -> str:
    key = re.sub(r"[^a-z]", "", (text or "").lower())
    return next((t for t in ("fulltime", "parttime", "contract", "intern") if t in key), "").replace(
        "intern", "internship"
    )


def openings(board: str, company: str, get=_get) -> list[dict]:
    kind, token = board.split(":", 1)
    data = json.loads(get(API[kind].format(token), 20_000_000)[1])
    if kind == "greenhouse":
        return [
            _row(kind, j["id"], j["title"], company, (j.get("location") or {}).get("name"), j["absolute_url"],
                 _plain(j.get("content")), False, j.get("first_published") or j.get("updated_at") or "")
            for j in data["jobs"]
        ]
    if kind == "lever":
        rows = []
        for j in data:
            categories = j.get("categories") or {}
            created = j.get("createdAt")
            posted = datetime.fromtimestamp(created / 1000, timezone.utc).isoformat() if created else ""
            rows.append(_row(kind, j["id"], j["text"], company, categories.get("location"), j["hostedUrl"],
                             j.get("descriptionPlain") or "", j.get("workplaceType") == "remote", posted,
                             _job_type(categories.get("commitment"))))
        return rows
    return [
        _row(kind, j["id"], j["title"], company, j.get("location"), j["jobUrl"], j.get("descriptionPlain") or "",
             bool(j.get("isRemote")), j.get("publishedAt") or "", _job_type(j.get("employmentType")))
        for j in data["jobs"]
        if j.get("isListed", True)
    ]

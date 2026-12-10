"""Company lists: remote-friendly ones from github.com/remoteintech/remote-jobs (ISC licence),
and ones that help you relocate from github.com/AndrewStetsenko/tech-jobs-with-relocation (CC0)."""

import io
import re
import tarfile
import urllib.request

import yaml

ARCHIVE = "https://codeload.github.com/remoteintech/remote-jobs/tar.gz/refs/heads/main"
RELOCATION = "https://raw.githubusercontent.com/AndrewStetsenko/tech-jobs-with-relocation/main/README.md"
MAX_BYTES = 30 * 1024 * 1024
# shown as the region, so the Region menu can list only these companies
RELOCATION_REGION = "relocation"


def download(url: str = ARCHIVE) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:
        return response.read(MAX_BYTES)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_relocation(readme: str) -> list[dict]:
    """Rows of the "Companies hiring internationally" table: | name | locations | careers url |"""
    companies = {}
    section = re.search(r"^#[^\n]*Companies hiring internationally[^\n]*\n(.*?)(?=^# |\Z)", readme, re.S | re.M)
    for line in (section.group(1) if section else "").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or not re.match(r"https?://", cells[2]):
            continue  # header, separator or anything else
        name, places, url = cells
        slug = _slug(name)
        if not slug:
            continue
        places = ", ".join(" ".join(p.split()) for p in re.split(r"<br\s*/?>", places) if p.strip())
        companies[slug] = {
            "slug": f"relocate-{slug}",
            "title": name,
            "website": "",
            "careers_url": url,
            "region": RELOCATION_REGION,
            "remote_policy": f"Hires from abroad and helps you relocate: {places}"[:300],
            "size": "",
            "technologies": [],
        }
    return list(companies.values())


def parse(archive: bytes) -> list[dict]:
    """Read company files straight from the archive; nothing is written to disk."""
    companies = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        for member in tar:
            if not (member.isfile() and "/src/companies/" in member.name and member.name.endswith(".md")):
                continue
            text = tar.extractfile(member).read(200_000).decode("utf-8", "replace")
            header = re.match(r"---\s*\n(.*?)\n---", text, re.S)
            if not header:
                continue
            try:
                data = yaml.safe_load(header.group(1))
            except yaml.YAMLError:
                continue
            if not isinstance(data, dict) or not data.get("title"):
                continue
            slug = member.name.rsplit("/", 1)[1][:-3]
            technologies = data.get("technologies")
            companies[slug] = {
                "slug": slug,
                "title": str(data["title"]),
                "website": str(data.get("website") or ""),
                "careers_url": str(data.get("careers_url") or ""),
                "region": str(data.get("region") or "other"),
                "remote_policy": str(data.get("remote_policy") or ""),
                "size": str(data.get("company_size") or ""),
                "technologies": [str(t) for t in technologies] if isinstance(technologies, list) else [],
            }
    return list(companies.values())

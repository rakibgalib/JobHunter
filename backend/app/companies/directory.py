"""Company list from github.com/remoteintech/remote-jobs (ISC licence)."""

import io
import re
import tarfile
import urllib.request

import yaml

ARCHIVE = "https://codeload.github.com/remoteintech/remote-jobs/tar.gz/refs/heads/main"
MAX_BYTES = 30 * 1024 * 1024


def download() -> bytes:
    with urllib.request.urlopen(ARCHIVE, timeout=60) as response:
        return response.read(MAX_BYTES)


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

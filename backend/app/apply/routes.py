"""How a given job can be applied for."""
import re
from urllib.parse import urlsplit

# your details are typed only into pages on these hosts
FORM_HOSTS = {
    "boards.greenhouse.io", "job-boards.greenhouse.io", "boards.eu.greenhouse.io",
    "job-boards.eu.greenhouse.io", "jobs.lever.co", "jobs.eu.lever.co", "jobs.ashbyhq.com",
}


def form_url(url: str) -> str:
    """The application form's address if the portal may fill it, else ''."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or host not in FORM_HOSTS or parts.username or parts.port:
        return ""
    path = parts.path.rstrip("/")
    for part, suffix in (("lever.co", "/apply"), ("ashbyhq.com", "/application")):
        if host.endswith(part) and not path.endswith(suffix):
            path += suffix
    return f"https://{host}{path}" + (f"?{parts.query}" if parts.query else "")


def apply_email(description: str) -> str:
    """An address the advert asks applications to be sent to, else ''."""
    for line in description.splitlines():
        if re.search(r"\b(apply|applications?|cv|resume|résumé)\b", line, re.I):
            found = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", line)
            if found and not re.match(r"(no-?reply|privacy|accommodations?|accessibility)@", found.group(), re.I):
                return found.group()
    return ""

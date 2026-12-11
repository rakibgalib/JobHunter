"""Gmail through Google's official sign-in (OAuth with PKCE) and the Gmail REST API."""
import base64
import hashlib
import html
import os
import re
import secrets
from datetime import datetime, timezone
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime
from urllib.parse import urlencode

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://gmail.googleapis.com/gmail/v1/users/me"
# read mail, and send what you approve; nothing to delete or change mail
SCOPES = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.send"
# leave out bulk mail; job alerts and newsletters are not worth a model call
INBOX_QUERY = "in:inbox newer_than:7d -category:promotions -category:social -category:forums"
MAX_BODY = 20000


class MailError(RuntimeError):
    """Safe to show: never contains a token or the client secret."""


def configured() -> bool:
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def new_verifier() -> tuple[str, str, str]:
    """state, PKCE verifier and its challenge"""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return secrets.token_urlsafe(24), verifier, challenge


def auth_url(redirect_uri: str, state: str, challenge: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": os.environ["GOOGLE_CLIENT_ID"], "redirect_uri": redirect_uri, "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "false",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })


def _check(response: httpx.Response, doing: str) -> dict:
    if response.status_code >= 400:
        try:
            detail = response.json()
            detail = detail.get("error_description") or detail.get("error", {}).get("message") or detail.get("error")
        except ValueError:
            detail = ""
        raise MailError(f"Google refused to {doing} ({response.status_code}){': ' + str(detail) if detail else ''}.")
    return response.json() if response.content else {}


class Gmail:
    def __init__(self, http: httpx.Client | None = None):
        self.http = http or httpx.Client(timeout=30.0)
        self.access_token: str | None = None

    def _token(self, **form) -> dict:
        form |= {"client_id": os.environ.get("GOOGLE_CLIENT_ID", ""), "client_secret": os.environ.get("GOOGLE_CLIENT_SECRET", "")}
        try:
            return _check(self.http.post(TOKEN_URL, data=form), "sign in")
        except httpx.HTTPError as exc:
            raise MailError(f"Could not reach Google: {type(exc).__name__}.") from exc

    def exchange(self, code: str, verifier: str, redirect_uri: str) -> str:
        """Returns the refresh token."""
        data = self._token(code=code, code_verifier=verifier, redirect_uri=redirect_uri, grant_type="authorization_code")
        granted = set(data.get("scope", "").split())
        if not set(SCOPES.split()) <= granted:
            raise MailError("Gmail access was not fully granted. Connect again and tick both boxes.")
        if not data.get("refresh_token"):
            raise MailError("Google sent no refresh token. Connect again.")
        self.access_token = data["access_token"]
        return data["refresh_token"]

    def refresh(self, refresh_token: str) -> None:
        try:
            self.access_token = self._token(refresh_token=refresh_token, grant_type="refresh_token")["access_token"]
        except MailError as exc:
            raise MailError(f"{exc} Gmail may need connecting again on the Messages page.") from exc

    def revoke(self, refresh_token: str) -> None:
        try:
            self.http.post(REVOKE_URL, data={"token": refresh_token})
        except httpx.HTTPError:
            pass  # forgetting it locally is what matters

    def _call(self, method: str, path: str, doing: str, **kwargs) -> dict:
        try:
            response = self.http.request(method, API + path, headers={"Authorization": f"Bearer {self.access_token}"}, **kwargs)
        except httpx.HTTPError as exc:
            raise MailError(f"Could not reach Gmail: {type(exc).__name__}.") from exc
        return _check(response, doing)

    def address(self) -> str:
        return self._call("GET", "/profile", "read the account")["emailAddress"]

    def recent_ids(self, limit: int = 25) -> list[str]:
        data = self._call("GET", "/messages", "list mail", params={"q": INBOX_QUERY, "maxResults": limit})
        return [m["id"] for m in data.get("messages", [])]

    def message(self, gmail_id: str) -> dict:
        return parse(self._call("GET", f"/messages/{gmail_id}", "read a message", params={"format": "full"}))

    def send(self, to: str, subject: str, body: str, thread_id: str = "", in_reply_to: str = "", references: str = "") -> str:
        mail = EmailMessage()
        mail["To"], mail["Subject"] = to, subject
        if in_reply_to:
            mail["In-Reply-To"] = in_reply_to
            mail["References"] = f"{references} {in_reply_to}".strip()
        mail.set_content(body)
        payload = {"raw": base64.urlsafe_b64encode(mail.as_bytes()).decode()}
        if thread_id:
            payload["threadId"] = thread_id
        return self._call("POST", "/messages/send", "send the email", json=payload)["id"]


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")


def _text(part: dict, want: str) -> str:
    if part.get("mimeType") == want and part.get("body", {}).get("data"):
        return _decode(part["body"]["data"])
    for child in part.get("parts", []):
        if found := _text(child, want):
            return found
    return ""


def _strip_html(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def parse(raw: dict) -> dict:
    headers = {h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])}
    body = _text(raw.get("payload", {}), "text/plain") or _strip_html(_text(raw.get("payload", {}), "text/html"))
    body = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", body)).strip()
    try:
        received = parsedate_to_datetime(headers["date"]).astimezone(timezone.utc).replace(tzinfo=None)
    except (KeyError, TypeError, ValueError):
        received = datetime.fromtimestamp(int(raw.get("internalDate", 0)) / 1000, timezone.utc).replace(tzinfo=None)
    return {
        "gmail_id": raw["id"], "thread_id": raw.get("threadId", ""),
        "message_id": headers.get("message-id", ""), "references": headers.get("references", ""),
        "sender": headers.get("from", ""), "reply_to": headers.get("reply-to", ""),
        "subject": headers.get("subject", "(no subject)"), "body": body[:MAX_BODY], "received_at": received,
    }


def address_of(header: str) -> str:
    found = [addr for _, addr in getaddresses([header]) if "@" in addr]
    return found[0] if found else ""

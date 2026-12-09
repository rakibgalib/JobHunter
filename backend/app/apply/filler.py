"""Type your details into an application form in a visible Edge window.

It only fills and attaches. It never clicks anything, so it cannot submit, tick a
consent box or answer a question for you.
"""
import logging
import queue
import re
import threading

log = logging.getLogger(__name__)

# (detail, CSS selectors used by Greenhouse, Lever and Ashby, label wording)
FIELDS = [
    ("full_name", ['input[name="name"]', 'input[name="_systemfield_name"]'], r"^(full )?name\b"),
    ("first_name", ["input#first_name"], r"^first name"),
    ("last_name", ["input#last_name"], r"^last name"),
    ("email", ["input#email", 'input[name="email"]', 'input[name="_systemfield_email"]'], r"^e-?mail"),
    ("phone", ["input#phone", 'input[name="phone"]'], r"^phone"),
    ("linkedin", ['input[name="urls[LinkedIn]"]'], r"linkedin"),
    ("location", ['input[name="location"]'], r"^(current )?location"),
    ("cover_letter", ["textarea#cover_letter_text", 'textarea[name="comments"]'], r"cover letter|additional information"),
]
RESUME = ["input#resume", 'input[type="file"][name="resume"]', 'input[type="file"]#_systemfield_resume']


def split_name(full: str) -> tuple[str, str]:
    first, _, last = full.strip().partition(" ")
    return first, last.strip()


def _first_empty(page, selectors, label):
    candidates = [page.locator(s) for s in selectors]
    candidates.append(page.get_by_label(re.compile(label, re.I)))
    for found in candidates:
        for i in range(found.count()):
            field = found.nth(i)
            kind = field.evaluate("e => e.tagName === 'TEXTAREA' ? 'text' : e.tagName === 'INPUT' ? e.type : ''")
            if kind in ("text", "email", "tel", "url") and field.is_visible() and not field.input_value():
                return field
    return None


def fill_page(page, details: dict, cv_path: str | None) -> list[str]:
    """Fill what is recognised and return the names of what was filled."""
    values = dict(details)
    values["first_name"], values["last_name"] = split_name(details.get("full_name", ""))
    filled = []
    # attach first: some forms read the CV and then overwrite fields
    if cv_path:
        for selector in RESUME:
            upload = page.locator(selector)
            if upload.count():
                upload.first.set_input_files(cv_path)
                filled.append("CV")
                page.wait_for_timeout(1500)
                break
    for name, selectors, label in FIELDS:
        value = values.get(name, "")
        if not value:
            continue
        try:
            field = _first_empty(page, selectors, label)
            if field:
                field.fill(value)
                filled.append(name.replace("_", " "))
        except Exception as exc:  # one odd field must not stop the rest
            log.warning("could not fill %s: %s", name, exc)
    return filled


def _session(url: str, details: dict, cv_path: str | None, result: queue.Queue) -> None:
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="msedge", headless=False)
            page = browser.new_page(no_viewport=True)
            page.goto(url, timeout=45000)
            try:
                page.wait_for_selector('input[type="file"], input#email, input[type="email"], input[name="email"]', timeout=15000)
            except Exception:
                pass  # fill whatever is there
            result.put((fill_page(page, details, cv_path), ""))
            page.wait_for_event("close", timeout=0)  # the window is yours until you close it
            browser.close()
    except Exception as exc:
        log.warning("form filling failed: %s", exc)
        result.put(([], str(exc).splitlines()[0][:300]))


def open_and_fill(url: str, details: dict, cv_path: str | None) -> tuple[list[str], str]:
    """Returns (what was filled, problem). The window stays open afterwards."""
    result: queue.Queue = queue.Queue()
    threading.Thread(target=_session, args=(url, details, cv_path, result), daemon=True).start()
    try:
        return result.get(timeout=90)
    except queue.Empty:
        return [], "The page took too long. Check the Edge window."

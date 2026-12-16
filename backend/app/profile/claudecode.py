"""Claude through the Claude Code program on this computer, using its own sign-in (no API key).

Each request runs `claude -p` with its tools switched off and no saved session. The app never sees
the login: Claude Code keeps it. Tool calls are asked for as JSON and read back, since this route
has no native tool-calling. Replies are shaped like Claude's, as in gemini.py.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from types import SimpleNamespace

from .errors import AIError

PREFIX = "claude-code:"
MODELS = {"claude-code:opus": "Claude Opus (Claude Code sign-in)", "claude-code:sonnet": "Claude Sonnet (Claude Code sign-in)",
          "claude-code:haiku": "Claude Haiku (Claude Code sign-in)"}
NOT_INSTALLED = "Claude Code is not installed on this computer. Install it, then sign in on the Settings page."
PROTOCOL = """Reply with one JSON object and nothing else, shaped exactly like this:
{"text": "what to say to the user, or an empty string", "tool_calls": [{"name": "tool name", "input": {}}]}
Leave tool_calls empty when you need no tool. Ask for a tool only when it helps; you will get its result next."""


def program() -> str | None:
    return shutil.which("claude")


def _env() -> dict:
    # a key in the environment would override the sign-in, so the child never sees one
    return {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_OAUTH"))}


def _run(args: list[str], prompt: str, timeout: float) -> subprocess.CompletedProcess:
    exe = program()
    if not exe:
        raise AIError(NOT_INSTALLED)
    try:
        with tempfile.TemporaryDirectory() as cwd:  # empty folder: no project files or CLAUDE.md are picked up
            return subprocess.run([exe, *args], input=prompt, capture_output=True, text=True, encoding="utf-8",
                                  timeout=timeout, cwd=cwd, env=_env())
    except subprocess.TimeoutExpired as exc:
        raise AIError("Claude Code took too long to answer. Try again.") from exc
    except OSError as exc:
        raise AIError(f"Could not start Claude Code: {exc.strerror}") from exc


_cache: dict = {"at": 0.0, "value": None}


def status(fresh: bool = False) -> dict:
    """Whether Claude Code is installed and signed in. Only safe fields are returned.
    Cached for a minute, because pages ask often and each check starts a program."""
    if not fresh and _cache["value"] and time.monotonic() - _cache["at"] < 60:
        return _cache["value"]
    if not program():
        value = {"installed": False, "signed_in": False, "email": "", "plan": ""}
    else:
        try:
            info = json.loads(_run(["auth", "status"], "", 20).stdout)
            value = {"installed": True, "signed_in": bool(info.get("loggedIn")), "email": info.get("email") or "",
                     "plan": info.get("subscriptionType") or ""}
        except (AIError, ValueError):
            value = {"installed": True, "signed_in": False, "email": "", "plan": ""}
    _cache.update(at=time.monotonic(), value=value)
    return value


def signed_in() -> bool:
    return status()["signed_in"]


def sign_in() -> None:
    """Opens the browser sign-in (Google or email) on this computer and returns at once."""
    exe = program()
    if not exe:
        raise AIError(NOT_INSTALLED)
    try:
        subprocess.Popen([exe, "auth", "login"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=_env(), cwd=tempfile.gettempdir())
    except OSError as exc:
        raise AIError(f"Could not start Claude Code: {exc.strerror}") from exc


def sign_out() -> None:
    _run(["auth", "logout"], "", 20)
    _cache["value"] = None


def _transcript(messages: list) -> str:
    lines, names = [], {}
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            lines.append(f"{message['role'].upper()}: {content}")
        elif message["role"] == "assistant":
            for block in content:
                if block.type == "text" and block.text:
                    lines.append(f"ASSISTANT: {block.text}")
                elif block.type == "tool_use":
                    names[block.id] = block.name
                    lines.append(f"ASSISTANT asked for tool {block.name}: {json.dumps(block.input)}")
        else:
            for result in content:
                kind = "error from" if result.get("is_error") else "result of"
                lines.append(f"TOOL {kind} {names.get(result['tool_use_id'], 'tool')}: {result['content']}")
    return "\n\n".join(lines)


def _tools_text(tools: list) -> str:
    return "Tools you can ask for:\n" + "\n".join(
        f"- {t['name']}: {t['description']} Input schema: {json.dumps(t['input_schema'])}" for t in tools)


REMINDER = ("\n\n---\nThe conversation so far is above. Now write your next reply as the one JSON object described in the "
            "instructions: {\"text\": ..., \"tool_calls\": [...]}. No XML, no code fences, nothing else.")


def _json_from(text: str) -> dict | None:
    """The reply object, or None when the model did not follow the format."""
    try:
        found = json.loads(text[text.find("{"): text.rfind("}") + 1])
    except ValueError:
        found = None
    if isinstance(found, dict) and ("text" in found or "tool_calls" in found):
        return found
    if "<invoke" in text or "</invoke" in text or "<function_calls" in text:
        return None  # it wrote tool-call markup instead; never show that to the user
    return {"text": text.strip(), "tool_calls": []}  # plain words are still an answer


def generate(model: str, system: str, messages: list, max_tokens: int, timeout: float,
             tools: list | None = None, json_only: bool = False) -> SimpleNamespace:
    """One request, in the same shape as gemini.generate. `max_tokens` is not settable here."""
    alias = model.removeprefix(PREFIX)
    if json_only:
        full = system  # the caller already described the JSON it wants
    else:
        full = f"{system}\n\n{_tools_text(tools) if tools else ''}\n\n{PROTOCOL}"
    prompt = _transcript(messages) + ("" if json_only else REMINDER)
    for attempt in range(2):  # one more try if the reply is not in the asked format
        done = _run(["-p", "--output-format", "json", "--model", alias, "--system-prompt", full, "--tools", "",
                     "--no-session-persistence", "--setting-sources", "", "--disable-slash-commands", "--strict-mcp-config"],
                    prompt, timeout)
        try:
            body = json.loads(done.stdout)
        except ValueError:
            body = {}
        if done.returncode != 0 or body.get("is_error"):
            raise AIError(_explain(f"{body.get('result', '')} {done.stderr}"))
        text = str(body.get("result", ""))
        if json_only:
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason="end_turn")
        answer = _json_from(text)
        if answer is not None:
            break
    else:
        raise AIError("Claude Code did not answer in the expected format. Try again.")
    content, number = [], len(messages)
    if str(answer.get("text") or "").strip():
        content.append(SimpleNamespace(type="text", text=str(answer["text"])))
    known = {t["name"] for t in tools or []}
    for i, call in enumerate(answer.get("tool_calls") or []):
        if isinstance(call, dict) and call.get("name") in known and isinstance(call.get("input", {}), dict):
            content.append(SimpleNamespace(type="tool_use", id=f"cc-{number}-{i}", name=call["name"], input=call.get("input", {})))
    return SimpleNamespace(content=content, stop_reason="tool_use" if any(b.type == "tool_use" for b in content) else "end_turn")


def _explain(detail: str) -> str:
    low = detail.lower()
    if "not logged in" in low or "/login" in low or "authentication" in low or "oauth" in low:
        return "Claude Code is not signed in. Use the sign-in button on the Settings page."
    if "rate limit" in low or "usage limit" in low or "limit reached" in low:
        return "Your Claude plan limit is reached. Try again later."
    return f"Claude Code could not answer: {' '.join(detail.split())[:200]}"

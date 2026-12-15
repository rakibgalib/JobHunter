"""Gemini with a Google AI Studio key, over its REST API. Replies are shaped like Claude's."""
import os
from types import SimpleNamespace

import httpx

from .errors import AIError

URL = "https://generativelanguage.googleapis.com/v1beta"
NOT_FOR_CHAT = ("tts", "image", "audio", "live", "embedding", "robotics", "computer-use", "transcribe", "omni", "banana")


def _call(method: str, path: str, timeout: float, **kwargs) -> dict:
    try:
        response = httpx.request(method, f"{URL}/{path}", timeout=timeout,
                                 headers={"x-goog-api-key": os.environ.get("GEMINI_API_KEY", "")}, **kwargs)
    except httpx.HTTPError as exc:
        raise AIError("Could not reach Gemini. Check your internet connection.") from exc
    try:
        body = response.json()
    except ValueError:
        body = None
    if response.is_success and isinstance(body, dict):
        return body
    message = str(((body or {}).get("error") or {}).get("message", ""))[:300] if isinstance(body, dict) else ""
    if response.status_code in (401, 403) or "API key" in message:
        raise AIError("Gemini rejected the API key.")
    if response.status_code == 429:
        raise AIError("Gemini is rate limiting requests, or the free limit is used up. Try again later.")
    raise AIError(f"Gemini returned an error ({response.status_code}): {message}")


def models() -> list[dict]:
    """The Gemini models this key can chat with."""
    found, page = [], {"pageSize": 1000}
    while True:
        body = _call("GET", "models", 20, params=page)
        for m in body.get("models", []):
            name = str(m.get("name", "")).removeprefix("models/")
            if (name.startswith("gemini-") and "generateContent" in m.get("supportedGenerationMethods", [])
                    and not any(word in name for word in NOT_FOR_CHAT)):
                found.append({"id": name, "name": m.get("displayName") or name})
        if not body.get("nextPageToken"):
            return sorted(found, key=lambda m: m["name"].lower())
        page["pageToken"] = body["nextPageToken"]


def _inline(node, defs: dict):
    """Replace "$ref" with what it points to; Google does not promise to follow references."""
    if isinstance(node, list):
        return [_inline(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        node = {**defs[node["$ref"].rsplit("/", 1)[-1]], **{k: v for k, v in node.items() if k != "$ref"}}
    return {k: _inline(v, defs) for k, v in node.items() if k != "$defs"}


def _contents(messages: list) -> list[dict]:
    contents, calls = [], {}
    for message in messages:
        content = message["content"]
        if isinstance(content, str):
            parts = [{"text": content}]
        elif message["role"] == "assistant":
            # sent back exactly as received: Gemini rejects a tool call that lost its thought signature
            parts = [block.part for block in content]
            calls.update({b.id: b.part["functionCall"] for b in content if b.type == "tool_use"})
        else:
            parts = []
            for result in content:
                call = calls[result["tool_use_id"]]
                answer = {"name": call["name"], "response": {"error" if result.get("is_error") else "result": result["content"]}}
                if "id" in call:
                    answer["id"] = call["id"]
                parts.append({"functionResponse": answer})
        contents.append({"role": "model" if message["role"] == "assistant" else "user", "parts": parts})
    return contents


def _block(part: dict, number: int) -> SimpleNamespace:
    call = part.get("functionCall")
    if call:
        return SimpleNamespace(type="tool_use", id=call.get("id") or f"call-{number}", name=call["name"],
                               input=call.get("args") or {}, part=part)
    if "text" in part and not part.get("thought"):
        return SimpleNamespace(type="text", text=part["text"], part=part)
    return SimpleNamespace(type="other", part=part)


def generate(model: str, system: str, messages: list, max_tokens: int, timeout: float,
             tools: list | None = None, json_only: bool = False) -> SimpleNamespace:
    """One request. `messages` and `tools` are in the Claude format used by the assistant."""
    config = {"maxOutputTokens": max_tokens}
    if json_only:
        config["responseMimeType"] = "application/json"
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": _contents(messages),
            "generationConfig": config}
    if tools:
        body["tools"] = [{"functionDeclarations": [
            {"name": t["name"], "description": t["description"], "parametersJsonSchema": _inline(t["input_schema"], t["input_schema"].get("$defs", {}))}
            for t in tools]}]
    answer = _call("POST", f"models/{model}:generateContent", timeout, json=body)

    candidate = (answer.get("candidates") or [None])[0]
    if candidate is None:  # the prompt itself was blocked
        return SimpleNamespace(content=[], stop_reason="refusal")
    finish = candidate.get("finishReason", "STOP")
    parts = (candidate.get("content") or {}).get("parts") or []
    # numbered by position in the conversation, so ids stay unique when Gemini sends none
    content = [_block(part, f"{len(messages)}-{i}") for i, part in enumerate(parts)]
    if finish == "MAX_TOKENS":
        stop = "max_tokens"
    elif finish in ("SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII"):
        stop = "refusal"
    elif finish != "STOP":
        raise AIError(f"Gemini did not finish the request ({finish}). Try again.")
    else:
        stop = "tool_use" if any(b.type == "tool_use" for b in content) else "end_turn"
    return SimpleNamespace(content=content, stop_reason=stop)

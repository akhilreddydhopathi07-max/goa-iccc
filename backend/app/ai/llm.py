"""Thin wrapper around the Anthropic Claude API. All prompts ask for strict JSON."""
import base64
import json
import logging
import re

from ..config import get_settings

log = logging.getLogger("ai.llm")


class AIUnavailable(RuntimeError):
    pass


def ai_enabled() -> bool:
    return bool(get_settings().anthropic_api_key)


def _client():
    s = get_settings()
    if not s.anthropic_api_key:
        raise AIUnavailable("ANTHROPIC_API_KEY is not configured")
    import anthropic
    return anthropic.Anthropic(api_key=s.anthropic_api_key)


def _parse_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def complete_json(system: str, user: str, images: list[tuple[bytes, str]] | None = None, max_tokens: int = 4000):
    """Send text (+ optional images as (bytes, media_type)) and parse a JSON reply."""
    s = get_settings()
    content = []
    for data, media in images or []:
        content.append({"type": "image", "source": {"type": "base64", "media_type": media,
                                                     "data": base64.b64encode(data).decode()}})
    content.append({"type": "text", "text": user})
    resp = _client().messages.create(model=s.anthropic_model, max_tokens=max_tokens, system=system,
                                     messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    try:
        return _parse_json(text), s.anthropic_model
    except Exception as e:  # noqa: BLE001
        log.warning("Could not parse model JSON: %s", text[:400])
        raise AIUnavailable(f"Model returned unparseable output: {e}")

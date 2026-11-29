"""Thin wrapper around the OpenAI API (vision + JSON extraction). All prompts ask for strict JSON."""
import base64
import json
import logging
import re

from ..config import get_settings

log = logging.getLogger("ai.llm")


class AIUnavailable(RuntimeError):
    pass


def ai_enabled() -> bool:
    return bool(get_settings().openai_api_key)


def _client():
    s = get_settings()
    if not s.openai_api_key:
        raise AIUnavailable("OPENAI_API_KEY is not configured")
    from openai import OpenAI
    return OpenAI(api_key=s.openai_api_key, timeout=180)


def _parse_json(text: str):
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def complete_json(system: str, user: str, images: list[tuple[bytes, str]] | None = None, max_tokens: int = 4000,
                  fast: bool = False):
    """Send text (+ optional images as (bytes, media_type)) and parse a JSON reply. Returns (data, model)."""
    s = get_settings()
    model = s.openai_fast_model if fast else s.openai_model
    content = [{"type": "text", "text": user}]
    for data, media in images or []:
        content.append({"type": "image_url", "image_url": {"url": f"data:{media};base64,{base64.b64encode(data).decode()}",
                                                           "detail": "high"}})
    try:
        resp = _client().chat.completions.create(
            model=model, response_format={"type": "json_object"}, max_completion_tokens=max_tokens + 6000,
            messages=[{"role": "system", "content": system + " Respond with a single JSON object."},
                      {"role": "user", "content": content}])
    except AIUnavailable:
        raise
    except Exception as e:  # noqa: BLE001 — network/quota/model errors must never break the workflow
        log.warning("OpenAI call failed: %s", e)
        raise AIUnavailable(f"AI service error: {e}")
    text = resp.choices[0].message.content
    try:
        return _parse_json(text), model
    except Exception as e:  # noqa: BLE001
        log.warning("Could not parse model JSON: %s", (text or "")[:400])
        raise AIUnavailable(f"Model returned unparseable output: {e}")

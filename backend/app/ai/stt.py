"""Speech-to-text for the AI call logger (RFP I01). Uses OpenAI Whisper when OPENAI_API_KEY is set."""
import io

from ..config import get_settings
from .llm import AIUnavailable


def stt_enabled() -> bool:
    return bool(get_settings().openai_api_key)


def transcribe(audio: bytes, filename: str, mime: str | None = None) -> dict:
    s = get_settings()
    if not s.openai_api_key:
        raise AIUnavailable("OPENAI_API_KEY is not configured for speech-to-text")
    from openai import OpenAI
    client = OpenAI(api_key=s.openai_api_key)
    f = io.BytesIO(audio)
    f.name = filename or "call.webm"
    res = client.audio.transcriptions.create(model=s.stt_model, file=f, response_format="verbose_json")
    return {"text": res.text, "language": getattr(res, "language", None), "duration": getattr(res, "duration", None)}

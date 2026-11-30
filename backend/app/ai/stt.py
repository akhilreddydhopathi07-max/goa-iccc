"""Speech-to-text for the AI call logger (RFP I01) via OpenAI transcription models."""
import io

from ..config import get_settings
from .llm import AIUnavailable


def stt_enabled() -> bool:
    return bool(get_settings().openai_api_key)


HINT = {"en": ("en", "The caller speaks English."), "hi": ("hi", "The caller speaks Hindi (Devanagari)."),
        "mr": ("mr", "The caller speaks Marathi (Devanagari)."),
        "kok": (None, "The caller speaks Konkani (Goan Konkani, write in Devanagari). Words like 'उजो' (fire), 'घर' (house), 'बेगीन या' (come quickly).")}


def transcribe(audio: bytes, filename: str, mime: str | None = None, language: str | None = None) -> dict:
    s = get_settings()
    if not s.openai_api_key:
        raise AIUnavailable("OPENAI_API_KEY is not configured for speech-to-text")
    from openai import OpenAI
    client = OpenAI(api_key=s.openai_api_key, timeout=180)
    f = io.BytesIO(audio)
    f.name = filename or "call.webm"
    prompt = ("Emergency call to Goa Fire & Emergency Services. May mix English, Konkani, Marathi and Hindi. "
              "Places: Panaji, Margao, Mapusa, Vasco, Ponda, Porvorim, Calangute, Verna, Valpoi, Bicholim, Canacona.")
    iso, extra = HINT.get(language or "", (None, ""))
    prompt = (prompt + " " + extra).strip()
    kw = {"language": iso} if iso else {}
    try:
        if s.stt_model.startswith("whisper"):
            res = client.audio.transcriptions.create(model=s.stt_model, file=f, response_format="verbose_json", prompt=prompt, **kw)
            return {"text": res.text, "language": getattr(res, "language", None) or language, "duration": getattr(res, "duration", None)}
        res = client.audio.transcriptions.create(model=s.stt_model, file=f, response_format="json", prompt=prompt, **kw)
        return {"text": res.text, "language": language, "duration": None}
    except Exception as e:  # noqa: BLE001
        raise AIUnavailable(f"Speech-to-text error: {e}")

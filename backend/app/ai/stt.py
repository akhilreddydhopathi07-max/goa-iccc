"""Speech-to-text for the AI call logger (RFP I01) via OpenAI transcription models."""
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
    client = OpenAI(api_key=s.openai_api_key, timeout=180)
    f = io.BytesIO(audio)
    f.name = filename or "call.webm"
    prompt = ("Emergency call to Goa Fire & Emergency Services. May mix English, Konkani, Marathi and Hindi. "
              "Places: Panaji, Margao, Mapusa, Vasco, Ponda, Porvorim, Calangute, Verna, Valpoi, Bicholim, Canacona.")
    try:
        if s.stt_model.startswith("whisper"):
            res = client.audio.transcriptions.create(model=s.stt_model, file=f, response_format="verbose_json", prompt=prompt)
            return {"text": res.text, "language": getattr(res, "language", None), "duration": getattr(res, "duration", None)}
        res = client.audio.transcriptions.create(model=s.stt_model, file=f, response_format="json", prompt=prompt)
        return {"text": res.text, "language": None, "duration": None}
    except Exception as e:  # noqa: BLE001
        raise AIUnavailable(f"Speech-to-text error: {e}")

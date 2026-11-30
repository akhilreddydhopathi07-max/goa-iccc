from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Goa Agni Rakhonn — Integrated Goa Fire & Emergency Services Platform"
    database_url: str = "postgresql+psycopg://postgres@/goaiccc?host=/tmp"
    jwt_secret: str = "change-me-in-railway"
    jwt_minutes: int = 720
    demo_mode: bool = True  # seeds synthetic data and shows demo logins

    openai_api_key: str | None = None
    openai_model: str = "gpt-5.4"            # vision: NOC plan analysis, document OCR
    openai_fast_model: str = "gpt-5.4-mini"  # call transcript extraction
    stt_model: str = "gpt-4o-transcribe"     # speech-to-text (use whisper-1 for language detection + duration)

    cors_origins: str = "*"
    weather_provider: str = "open-meteo"  # interim until IMD API access is granted

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        # Railway provides postgres:// or postgresql:// — force psycopg3 driver
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()

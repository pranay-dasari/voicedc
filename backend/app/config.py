"""Environment-driven settings (12-factor). No credentials have defaults."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, env_ignore_empty=True, extra="ignore")

    database_url: SecretStr
    app_secret: SecretStr
    allowed_origins: str = ""
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    gemini_mode: Literal["mock", "live"] = "mock"
    gemini_api_key: SecretStr | None = None
    gemini_live_model: str | None = None
    audio_in_sample_rate: int | None = None
    audio_out_sample_rate: int | None = None

    draft_ttl_seconds: int = 300
    confirm_window_seconds: int = 20
    max_session_seconds: int = 180
    demo_pins: SecretStr | None = None

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

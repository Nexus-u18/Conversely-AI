"""Validated configuration for the Conversely AI agent.

Secrets are wrapped in SecretStr so they are never accidentally printed or
serialized in logs, tracebacks, or debug dumps.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AGENT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Environment-driven settings for the Conversely AI voice agent."""

    model_config = SettingsConfigDict(
        env_file=str(AGENT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # LiveKit Cloud
    livekit_url: str = Field(default="")
    livekit_api_key: SecretStr = Field(default=SecretStr(""))
    livekit_api_secret: SecretStr = Field(default=SecretStr(""))
    livekit_agent_name: str = Field(default="conversely-agent")

    # Sarvam AI (STT & TTS)
    sarvam_api_key: SecretStr = Field(default=SecretStr(""))
    sarvam_stt_model: str = Field(default="saaras:v4")
    sarvam_tts_model: str = Field(default="bulbul:v4-flash")
    sarvam_tts_speaker: str = Field(default="shubh_enhi_companion")
    sarvam_tts_sample_rate: int = Field(default=22050)

    # LLM Providers (Groq primary, Gemini backup)
    groq_api_key: SecretStr = Field(default=SecretStr(""))
    groq_model: str = Field(default="")
    google_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_api_key: SecretStr = Field(default=SecretStr(""))
    gemini_model: str = Field(default="")
    llm_primary_provider: Literal["groq", "gemini"] = Field(default="groq")
    llm_timeout_seconds: float = Field(default=8.0, gt=0.5, le=30.0)
    llm_max_tokens: int = Field(default=600, ge=100, le=2048)

    # Optional FastAPI backend callback for durable summary storage
    backend_base_url: str = Field(default="")
    agent_shared_secret: SecretStr = Field(default=SecretStr(""))

    # Runtime tuning & resource controls
    log_level: str = Field(default="INFO")
    max_call_duration_seconds: int = Field(default=1800, ge=60, le=7200)
    echo_cooldown_ms: int = Field(default=450, ge=0, le=2000)
    tts_cache_enabled: bool = Field(default=True)
    usage_tracker_path: str = Field(default="data/usage_tracker.json")
    tts_cache_dir: str = Field(default="data/tts_cache")

    @field_validator("sarvam_tts_sample_rate")
    @classmethod
    def validate_sample_rate(cls, value: int) -> int:
        allowed = {8000, 16000, 22050, 24000}
        if value not in allowed:
            raise ValueError(f"sarvam_tts_sample_rate must be one of {sorted(allowed)}")
        return value

    @property
    def effective_gemini_key(self) -> str:
        """Return whichever Gemini env var is populated (GOOGLE_API_KEY or GEMINI_API_KEY)."""
        primary = self.google_api_key.get_secret_value().strip()
        if primary:
            return primary
        return self.gemini_api_key.get_secret_value().strip()

    @property
    def resolved_usage_tracker_path(self) -> Path:
        path = Path(self.usage_tracker_path)
        return path if path.is_absolute() else AGENT_ROOT / path

    @property
    def resolved_tts_cache_dir(self) -> Path:
        path = Path(self.tts_cache_dir)
        return path if path.is_absolute() else AGENT_ROOT / path

    def secret_values(self) -> tuple[str, ...]:
        """Return non-empty secret strings for log redaction (never print directly)."""
        raw = [
            self.livekit_api_key.get_secret_value(),
            self.livekit_api_secret.get_secret_value(),
            self.sarvam_api_key.get_secret_value(),
            self.groq_api_key.get_secret_value(),
            self.google_api_key.get_secret_value(),
            self.gemini_api_key.get_secret_value(),
            self.agent_shared_secret.get_secret_value(),
        ]
        return tuple(v for v in raw if v and len(v) >= 6)

    def readiness_summary(self) -> dict[str, bool]:
        """Return presence booleans only — safe to log or report."""
        return {
            "livekit_url": bool(self.livekit_url.strip()),
            "livekit_api_key": bool(self.livekit_api_key.get_secret_value().strip()),
            "livekit_api_secret": bool(self.livekit_api_secret.get_secret_value().strip()),
            "sarvam_api_key": bool(self.sarvam_api_key.get_secret_value().strip()),
            "groq_api_key": bool(self.groq_api_key.get_secret_value().strip()),
            "gemini_api_key": bool(self.effective_gemini_key),
            "backend_callback_configured": bool(
                self.backend_base_url.strip() and self.agent_shared_secret.get_secret_value().strip()
            ),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()

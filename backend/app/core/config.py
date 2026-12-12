"""Application configuration loaded from environment variables."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, List, Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

logger = logging.getLogger(__name__)

# Project root (parent of backend/)
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(DEFAULT_ENV_FILE) if DEFAULT_ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "KiranaIQ V2"
    app_env: str = "development"
    app_debug: bool = False
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(48))

    # Isolated V2 DB & Storage so V1 artifacts remain untouched
    v2_database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'kiranaiq_v2.db').as_posix()}"
    v2_storage_dir: str = str(PROJECT_ROOT / "storage" / "invoices")
    storage_backend: str = "local"  # "local" | "s3"
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_region: str = "auto"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_prefix: str = "invoices"
    max_upload_size_mb: int = 5

    # CORS origins for Vite frontend
    cors_origins: Annotated[List[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )

    # AI Extraction Provider
    ai_provider: str = "mock"  # "mock" | "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_timeout_seconds: int = 30

    # Notification Provider
    notification_provider: str = "mock"  # "mock" | "telegram"
    telegram_bot_token: str = ""
    telegram_bot_username: str = ""
    telegram_chat_id: str = ""
    telegram_webhook_secret: str = ""
    telegram_timeout_seconds: int = 10
    telegram_link_ttl_minutes: int = 15
    telegram_polling_enabled: bool = False

    # Optional WhatsApp Cloud API Intake (credentials from env only)
    whatsapp_enabled: bool = False
    whatsapp_access_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_api_version: str = "v21.0"

    # Procurement thresholds
    price_alert_lookback_days: int = 30
    price_alert_min_gap_pct: float = 2.0
    price_alert_min_gap_paise: int = 100

    # Auth & Rate limiting
    allow_self_registration: bool = True
    session_max_age_seconds: int = 604800  # 7 days
    session_https_only: Optional[bool] = None
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = 15
    rate_limit_api_per_minute: int = 120

    # Background notification sweep
    notification_sweep_enabled: bool = True
    notification_sweep_interval_seconds: int = 60

    # SMTP Email Delivery (Password Reset OTP)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_use_tls: bool = True

    # Password Reset OTP policy
    password_reset_otp_ttl_minutes: int = 10
    password_reset_resend_cooldown_seconds: int = 60
    password_reset_max_attempts: int = 5

    @field_validator("smtp_host", "smtp_username", "smtp_from_email", mode="before")
    @classmethod
    def _strip_smtp_strings(cls, value: object) -> str:
        if value is None:
            return ""
        return str(value).strip().strip('"').strip("'")

    @field_validator("smtp_port", mode="before")
    @classmethod
    def _parse_smtp_port(cls, value: object) -> int:
        if value is None or str(value).strip() == "":
            return 587
        return int(str(value).strip())

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> List[str]:
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str):
            return [v.strip() for v in value.split(",") if v.strip()]
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    @field_validator("secret_key", mode="before")
    @classmethod
    def _ensure_non_empty_secret(cls, value: object) -> str:
        text = str(value or "").strip()
        if (
            not text
            or text == "change-this-to-a-long-random-secret-in-production"
            or text.startswith("REPLACE_WITH_")
        ):
            logger.warning(
                "SECRET_KEY is unset or using placeholder; generating ephemeral key (set SECRET_KEY in .env for persistent sessions)."
            )
            return secrets.token_urlsafe(48)
        return text

    @model_validator(mode="after")
    def _reject_unreplaced_production_placeholders(self) -> "Settings":
        if self.is_production:
            for field_name in (
                "v2_database_url",
                "gemini_api_key",
                "telegram_bot_token",
                "telegram_webhook_secret",
            ):
                val = str(getattr(self, field_name, "") or "")
                if "REPLACE_WITH_" in val:
                    raise ValueError(
                        f"Production configuration error: {field_name} still contains an unreplaced placeholder."
                    )
        return self

    @property
    def storage_path(self) -> Path:
        return Path(self.v2_storage_dir).resolve()

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def effective_session_https_only(self) -> bool:
        if self.session_https_only is not None:
            return self.session_https_only
        return self.is_production


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

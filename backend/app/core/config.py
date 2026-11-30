"""Central application configuration.

All secrets come from environment variables (or a local, uncommitted .env file).
No secret has a default value: the application refuses to start without a JWT
secret, and AI / email / market integrations report themselves as "not
configured" instead of silently falling back to anything else.
"""
from __future__ import annotations

from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── Application ──────────────────────────────────────────────────────
    APP_NAME: str = "AgriMind AI"
    APP_ENV: str = "development"  # development | test | production
    API_PREFIX: str = "/api"

    # ── Database ─────────────────────────────────────────────────────────
    DATABASE_URL: str = "sqlite:///./agrimind_dev.db"

    # ── Auth ─────────────────────────────────────────────────────────────
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    REMEMBER_ME_REFRESH_DAYS: int = 30
    EMAIL_VERIFICATION_TOKEN_HOURS: int = 24
    PASSWORD_RESET_TOKEN_MINUTES: int = 30
    REQUIRE_EMAIL_VERIFICATION_FOR_LOGIN: bool = True
    LOGIN_MAX_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 15
    COOKIE_SECURE: bool | None = None  # defaults to True in production
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None
    RATE_LIMIT_ENABLED: bool = True
    # In-process reminder scheduler. With several server workers enable it on one
    # only, or disable it everywhere and run `python -m app.cli send-reminders` from cron.
    ENABLE_SCHEDULER: bool = True

    # ── Email ────────────────────────────────────────────────────────────
    EMAIL_BACKEND: str = "smtp"  # smtp | file (file = development only)
    DEV_MAIL_DIRECTORY: str = "./dev_mail"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_USE_SSL: bool = False
    EMAIL_FROM: str = ""

    # ── URLs / CORS ──────────────────────────────────────────────────────
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:5173"

    # ── Uploads ──────────────────────────────────────────────────────────
    UPLOAD_DIRECTORY: str = "./uploads"
    MAX_IMAGE_UPLOAD_MB: int = 8
    MAX_DOCUMENT_UPLOAD_MB: int = 15

    # ── Groq (the only hosted LLM provider) ──────────────────────────────
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = ""
    GROQ_VISION_MODEL: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_TIMEOUT_SECONDS: float = 60.0

    # ── Weather (Open-Meteo, no key required) ────────────────────────────
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"
    WEATHER_TIMEOUT_SECONDS: float = 15.0
    WEATHER_CACHE_MINUTES: int = 30

    # ── Official market prices (data.gov.in / AGMARKNET) ─────────────────
    DATA_GOV_IN_API_KEY: str = ""
    DATA_GOV_IN_MARKET_RESOURCE_ID: str = "9ef84268-d588-465a-a308-a864a43d0070"
    DATA_GOV_IN_BASE_URL: str = "https://api.data.gov.in/resource"
    MARKET_TIMEOUT_SECONDS: float = 20.0

    # ── RAG ──────────────────────────────────────────────────────────────
    EMBEDDING_BACKEND: str = "hashing"  # hashing | sentence-transformers
    EMBEDDING_MODEL: str = "sentence-transformers/all-MiniLM-L6-v2"
    RAG_TOP_K: int = 5
    RAG_MIN_SCORE: float = 0.08

    @field_validator("APP_ENV")
    @classmethod
    def _env(cls, v: str) -> str:
        v = v.lower().strip()
        if v not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test or production")
        return v

    @model_validator(mode="after")
    def _security_checks(self) -> "Settings":
        if not self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be set to a random value of at least 32 characters. "
                "Generate one with: python -c \"import secrets; print(secrets.token_urlsafe(48))\""
            )
        if self.APP_ENV == "production":
            if self.EMAIL_BACKEND != "smtp":
                raise ValueError("EMAIL_BACKEND=file is only permitted outside production")
            if self.DATABASE_URL.startswith("sqlite"):
                raise ValueError("Use PostgreSQL in production (SQLite is a development fallback only)")
        return self

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def cookie_secure(self) -> bool:
        return self.is_production if self.COOKIE_SECURE is None else self.COOKIE_SECURE

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def groq_configured(self) -> bool:
        return bool(self.GROQ_API_KEY and self.GROQ_MODEL)

    @property
    def smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAIL_FROM)

    @property
    def market_configured(self) -> bool:
        return bool(self.DATA_GOV_IN_API_KEY and self.DATA_GOV_IN_MARKET_RESOURCE_ID)


@lru_cache
def get_settings() -> Settings:
    return Settings()

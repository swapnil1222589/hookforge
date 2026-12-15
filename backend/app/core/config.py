"""Application configuration via environment variables."""

from functools import lru_cache 
from typing import Literal

from pydantic import Field, field_validator 
from pydantic_settings import BaseSettings, SettingsConfigDict 


class Settings(BaseSettings): 
    """Runtime settings for HookForge backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore", 
    )

    APP_NAME: str = "HookForge"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: Literal["development", "test", "staging", "production"] = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    PUBLIC_BASE_URL: str = "http://localhost:8000"

    # Security
    JWT_SECRET_KEY: str = Field(
        default="dev-only-change-me-in-production-use-32-plus-bytes-random-string"
    )
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Master key for envelope encryption (32-byte URL-safe base64 Fernet key) 
    SECRET_ENCRYPTION_KEY: str = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="  # noqa: S105

    # CORS
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://localhost:8080", "http://localhost"]

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./hookforge.db"

    # Redis & Worker
    REDIS_URL: str = "redis://localhost:6379/0"
    WORKER_INLINE_FALLBACK: bool = False

    # Ingestion
    MAX_INGEST_PAYLOAD_BYTES: int = 1_048_576  # 1 MiB
    DEFAULT_TIMESTAMP_TOLERANCE_SECONDS: int = 300
    RATE_LIMIT_PER_MINUTE: int = 120

    # Delivery
    DELIVERY_TIMEOUT_SECONDS: float = 10.0
    MAX_DELIVERY_RESPONSE_BYTES: int = 65_536  # 64 KiB
    ALLOW_PRIVATE_DELIVERY_URLS: bool = False

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()

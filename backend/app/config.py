from functools import lru_cache
import os
from pathlib import Path
import sys
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = BACKEND_ROOT / ".env"


def _resolve_env_file() -> str | None:
    """Block loading bundled or ambient .env files in frozen desktop builds or when suppressed."""
    if getattr(sys, "frozen", False):
        return None
    if os.environ.get("SMARTRETAIL_IGNORE_DOTENV") == "1":
        return None
    return str(ENV_FILE_PATH)


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or dev backend/.env."""

    model_config = SettingsConfigDict(
        env_file=_resolve_env_file(),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "SmartRetail API"
    database_url: str = Field(default="")

    jwt_secret_key: str = Field(default="")
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60

    cookie_name: str = "smartretail_access_token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    cors_origins: str = "http://localhost:5173,http://localhost:5175"
    default_gst_rate_percent: float = 12.0

    # Desktop runtime settings (strictly loopback-scoped)
    desktop_mode: bool = Field(default=False, validation_alias="SMARTRETAIL_DESKTOP_MODE")
    desktop_token: str = Field(default="", validation_alias="SMARTRETAIL_DESKTOP_TOKEN")
    desktop_data_dir: str = Field(default="", validation_alias="SMARTRETAIL_DATA_DIR")

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        return value.strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    # Dynamically honor SMARTRETAIL_IGNORE_DOTENV / sys.frozen across cache resets
    env_file = _resolve_env_file()
    return Settings(_env_file=env_file)  # type: ignore[call-arg]

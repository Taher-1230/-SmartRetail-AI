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
    jwt_access_token_expire_minutes: int = 480

    cookie_name: str = "smartretail_access_token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    cors_origins: str = "http://localhost:5173,http://localhost:5175"
    default_gst_rate_percent: float = 12.0

    # Desktop runtime settings (strictly loopback-scoped)
    desktop_mode: bool = Field(default=False, validation_alias="SMARTRETAIL_DESKTOP_MODE")
    desktop_token: str = Field(default="", validation_alias="SMARTRETAIL_DESKTOP_TOKEN")
    desktop_data_dir: str = Field(default="", validation_alias="SMARTRETAIL_DATA_DIR")
    active_env: Literal["production", "demo"] = Field(
        default="production",
        validation_alias="SMARTRETAIL_ACTIVE_ENV",
    )
    allow_local_recovery: bool = Field(
        default=False,
        validation_alias="SMARTRETAIL_ALLOW_LOCAL_RECOVERY",
    )

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        return value.strip()

    @field_validator("active_env", mode="before")
    @classmethod
    def normalize_active_env(cls, value: object) -> str:
        text = str(value or "production").strip().lower()
        return "demo" if text == "demo" else "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def uses_managed_desktop_database(self) -> bool:
        return self.desktop_mode and (self.active_env == "demo" or not self.database_url.strip())

    @property
    def local_recovery_enabled(self) -> bool:
        """Restrict browser-less local recovery endpoints to desktop/test mode or explicit local opt-in."""
        return bool(self.desktop_mode or self.app_env == "test" or self.allow_local_recovery)


@lru_cache
def get_settings() -> Settings:
    # Dynamically honor SMARTRETAIL_IGNORE_DOTENV / sys.frozen across cache resets
    env_file = _resolve_env_file()
    return Settings(_env_file=env_file)  # type: ignore[call-arg]

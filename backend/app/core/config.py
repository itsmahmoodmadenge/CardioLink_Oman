"""Application settings loaded from environment variables (12-factor)."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CARDIOLINK_", extra="ignore")

    environment: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "CardioLink Oman API"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://cardiolink:cardiolink_dev@localhost:5432/cardiolink"
    # Schema-owner connection for migrations and grants. Falls back to database_url (local dev).
    migration_database_url: str | None = None
    # Least-privilege runtime role that receives grants after migrations (None = single role).
    app_db_role: str | None = None

    # Secrets. Never commit real values. In production these come from a secrets manager.
    jwt_secret: SecretStr = Field(default=SecretStr("dev-only-change-me-dev-only-change-me"))
    jwt_issuer: str = "cardiolink-oman"
    jwt_audience: str = "cardiolink-api"
    access_token_ttl_seconds: int = 900
    refresh_token_ttl_seconds: int = 60 * 60 * 12
    mfa_token_ttl_seconds: int = 300

    # Base64 (urlsafe) 32-byte keys. Separate keys for encryption and blind indexing.
    field_encryption_key: SecretStr = Field(
        default=SecretStr("ZGV2LW9ubHktZmllbGQta2V5LTMyLWJ5dGVzLWxvbmc=")
    )
    blind_index_key: SecretStr = Field(
        default=SecretStr("ZGV2LW9ubHktYmxpbmQta2V5LTMyLWJ5dGVzLWxvbmc=")
    )

    mfa_enforced: bool = True
    login_max_failed_attempts: int = 5
    login_lockout_seconds: int = 900
    login_rate_limit_per_minute: int = 10

    # Break-glass emergency access (D-15): maximum grant length and minimum reason length.
    break_glass_max_minutes: int = 240
    break_glass_min_reason_chars: int = 20

    cors_origins: list[str] = []
    log_level: str = "INFO"

    @field_validator("jwt_secret")
    @classmethod
    def _secret_length(cls, v: SecretStr) -> SecretStr:
        if len(v.get_secret_value()) < 32:
            raise ValueError("jwt_secret must be at least 32 characters")
        return v

    def assert_production_safe(self) -> None:
        """Refuse to start in production with development defaults."""
        if self.environment != "production":
            return
        if "dev-only" in self.jwt_secret.get_secret_value():
            raise RuntimeError("Development JWT secret used in production")
        defaults = Settings.model_fields
        for name in ("field_encryption_key", "blind_index_key"):
            current = getattr(self, name).get_secret_value()
            if current == defaults[name].default.get_secret_value():
                raise RuntimeError(f"Development {name} used in production")
        if not self.mfa_enforced:
            raise RuntimeError("MFA must be enforced in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()

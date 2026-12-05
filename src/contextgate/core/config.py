"""Application settings loaded from environment variables and an optional .env file."""

from urllib.parse import quote
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    """Typed application configuration.

    Application values use the ``CONTEXTGATE_`` prefix, for example
    ``CONTEXTGATE_LOG_LEVEL=DEBUG``. Database values reuse the ``POSTGRES_*``
    variables that Docker Compose already reads, so credentials are defined once.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="CONTEXTGATE_",
        extra="ignore",
    )

    app_name: str = "ContextGate"
    environment: Literal["development", "testing", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Admin connection (table owner): migrations and the developer CLI only.
    postgres_host: str = Field(default="127.0.0.1", validation_alias="POSTGRES_HOST")
    postgres_port: int = Field(default=5433, validation_alias="POSTGRES_PORT")
    postgres_user: str = Field(validation_alias="POSTGRES_USER")
    postgres_password: SecretStr = Field(validation_alias="POSTGRES_PASSWORD")
    postgres_db: str = Field(validation_alias="POSTGRES_DB")

    # Restricted runtime role: the application connects as this role, so RLS applies.
    app_db_user: str = Field(default="contextgate_app", validation_alias="APP_DB_USER")
    app_db_password: SecretStr = Field(validation_alias="APP_DB_PASSWORD")

    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    jwt_private_key_path: Path = Path("keys/jwt_private.pem")
    jwt_public_key_path: Path = Path("keys/jwt_public.pem")
    jwt_issuer: str = "contextgate"
    jwt_audience: str = "contextgate-api"
    access_token_ttl_minutes: int = Field(default=15, ge=1)
    refresh_token_ttl_days: int = Field(default=7, ge=1)

    # Document upload
    max_upload_mb: int = Field(default=20, ge=1, le=100)
    storage_dir: Path = Path("data/uploads")
    
    # Redis (message broker for background jobs). Same variables Docker Compose uses.
    redis_host: str = Field(default="127.0.0.1", validation_alias="REDIS_HOST")
    redis_port: int = Field(default=6379, validation_alias="REDIS_PORT")
    redis_password: SecretStr = Field(validation_alias="REDIS_PASSWORD")

    @property
    def max_upload_bytes(self) -> int:
        """The upload size limit in bytes."""
        return self.max_upload_mb * 1024 * 1024

    @property
    def redis_url(self) -> str:
        """Redis URL for the Celery broker (database 0). The password is URL-encoded."""
        password = quote(self.redis_password.get_secret_value(), safe="")
        return f"redis://:{password}@{self.redis_host}:{self.redis_port}/0"
    
    @property
    def database_url(self) -> URL:
        """Admin URL (table owner, bypasses RLS). Used by Alembic and the CLI."""
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def app_database_url(self) -> URL:
        """Runtime URL for the restricted role. Row-Level Security applies to it."""
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.app_db_user,
            password=self.app_db_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()

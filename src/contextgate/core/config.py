from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="CG_", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"

    # cg_app: used by API / workers / MCP. Never the table owner (RLS depends on this).
    database_url: str = Field(min_length=1)
    # cg_owner: used only by Alembic.
    migration_database_url: str = Field(min_length=1)

    redis_url: str = Field(min_length=1)
    celery_broker_url: str = Field(min_length=1)

    readiness_timeout_s: float = 2.0


@lru_cache
def get_settings() -> Settings:
    # Fails fast with a clear pydantic error if a required variable is missing.
    return Settings()  # type: ignore[call-arg]
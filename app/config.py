"""Application settings, loaded from environment variables (12-factor style)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration.

    Every value can be overridden with an environment variable of the same
    name (case-insensitive), e.g. ``DATABASE_URL`` or ``LOG_LEVEL``.
    """

    app_name: str = "User Management API"
    app_version: str = "1.0.0"
    # SQLite by default so the API runs anywhere with zero setup.
    # In GCP we point this to Cloud SQL (PostgreSQL), e.g.
    # postgresql+psycopg2://user:pass@/db?host=/cloudsql/PROJECT:REGION:INSTANCE
    database_url: str = "sqlite:///./users.db"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

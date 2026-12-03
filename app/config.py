"""App settings, read from environment variables or the .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Variable names are case-insensitive: DATABASE_URL in .env fills database_url.
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # The defaults let the server and tests start without a .env file.
    # PostgreSQL connection: postgresql+psycopg://<user>:<password>@<host>:<port>/<database>
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/remini"
    # Base URL for photo links. For the tablet, use the laptop's IP instead of 127.0.0.1.
    media_base_url: str = "http://127.0.0.1:8000/media"


@lru_cache
def get_settings() -> Settings:
    """Read the settings once and reuse them."""
    return Settings()

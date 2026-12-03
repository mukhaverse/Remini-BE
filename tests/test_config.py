import pytest

from app.config import Settings


def test_settings_start_without_a_env_file(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MEDIA_BASE_URL", raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url.startswith("postgresql+psycopg://")
    assert settings.media_base_url == "http://127.0.0.1:8000/media"


def test_settings_read_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:pw@db-host:5432/remini_test")
    monkeypatch.setenv("MEDIA_BASE_URL", "http://192.168.1.20:8000/media")

    settings = Settings(_env_file=None)

    assert settings.database_url == "postgresql+psycopg://user:pw@db-host:5432/remini_test"
    assert settings.media_base_url == "http://192.168.1.20:8000/media"

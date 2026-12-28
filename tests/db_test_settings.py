from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseTestSettings(BaseSettings):
    test_database_url: str | None = None

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[1] / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )


def get_test_database_url() -> str | None:
    return DatabaseTestSettings().test_database_url

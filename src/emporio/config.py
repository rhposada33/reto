"""Typed application settings with project-root-relative local paths."""

from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "emporio-ai-agent"
    app_env: str = "development"
    log_level: str = "INFO"

    llm_provider: Literal["gemini"] = "gemini"
    llm_model: str = "gemini-2.5-flash"
    google_api_key: SecretStr = SecretStr("")
    llm_temperature: float = Field(default=0.1, ge=0, le=2)
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=2, ge=0)

    agent_max_iterations: int = Field(default=5, ge=1)
    agent_max_history_messages: int = Field(default=20, ge=1)

    database_url: str = "sqlite:///data/processed/emporio.db"

    embedding_model: str = "intfloat/multilingual-e5-small"
    vector_store_path: Path = Field(default_factory=lambda: PROJECT_ROOT / "data/processed/chroma")
    rag_top_k: int = Field(default=5, ge=1)

    raw_data_path: Path = Field(default_factory=lambda: PROJECT_ROOT / "data/raw")
    processed_data_path: Path = Field(default_factory=lambda: PROJECT_ROOT / "data/processed")
    synthetic_data_seed: int = 42
    synthetic_reference_date: date = date(2026, 12, 1)

    @field_validator("vector_store_path", "raw_data_path", "processed_data_path", mode="before")
    @classmethod
    def resolve_project_paths(cls, value: Path | str) -> Path:
        """Resolve relative configured paths from the repository root on every platform."""
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        return path.resolve()

    @field_validator("database_url")
    @classmethod
    def resolve_sqlite_database_path(cls, value: str) -> str:
        """Anchor relative SQLite database URLs to the repository root."""
        sqlite_prefix = "sqlite:///"
        if not value.startswith(sqlite_prefix):
            return value

        path_and_query = value[len(sqlite_prefix) :]
        if path_and_query == ":memory:":
            return value

        raw_path, separator, query = path_and_query.partition("?")
        database_path = Path(raw_path).expanduser()
        if not database_path.is_absolute():
            database_path = PROJECT_ROOT / database_path
        resolved_url = f"{sqlite_prefix}{database_path.resolve().as_posix()}"
        if separator:
            resolved_url = f"{resolved_url}?{query}"
        return resolved_url

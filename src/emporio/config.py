"""Typed application settings with project-root-relative local paths."""

import re
from datetime import date
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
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
    llm_model: str = "gemini-3.5-flash-lite"
    google_api_key: SecretStr = SecretStr("")
    llm_temperature: float = Field(default=0.1, ge=0, le=2)
    llm_timeout_seconds: float = Field(default=30, gt=0)
    llm_max_retries: int = Field(default=2, ge=0)

    agent_max_iterations: int = Field(default=5, ge=1)
    agent_max_history_messages: int = Field(default=20, ge=1)

    database_url: str = "sqlite:///data/processed/emporio.db"

    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_model_revision: str = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
    embedding_device: Literal["cpu"] = "cpu"
    embedding_batch_size: int = Field(default=16, ge=1)
    vector_store_path: Path = Field(default_factory=lambda: PROJECT_ROOT / "data/processed/chroma")
    vector_collection_name: str = "store_policies"
    vector_distance_metric: Literal["cosine"] = "cosine"
    rag_top_k: int = Field(default=5, ge=1)
    rag_max_top_k: int = Field(default=10, ge=1, le=100)
    rag_chunk_size_tokens: int = Field(default=300, ge=1)
    rag_chunk_overlap_tokens: int = Field(default=50, ge=0)

    @field_validator("vector_collection_name")
    @classmethod
    def validate_vector_collection_name(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,510}[A-Za-z0-9]", value):
            raise ValueError("Invalid ChromaDB collection name")
        if ".." in value or re.fullmatch(r"\d+\.\d+\.\d+\.\d+", value):
            raise ValueError("Invalid ChromaDB collection name")
        return value

    @model_validator(mode="after")
    def validate_chunk_overlap(self) -> Self:
        if self.rag_chunk_overlap_tokens >= self.rag_chunk_size_tokens:
            raise ValueError("Chunk overlap must be smaller than chunk size")
        if self.rag_top_k > self.rag_max_top_k:
            raise ValueError("Default top k cannot exceed maximum top k")
        return self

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

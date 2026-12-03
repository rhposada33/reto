"""Composition root entry points for application initialization."""

from pathlib import Path

from emporio.config import PROJECT_ROOT, Settings


def load_settings(env_file: str | Path | None = PROJECT_ROOT / ".env") -> Settings:
    """Load validated settings without initializing external integrations."""
    # Pydantic supports `_env_file` at runtime, though its constructor stubs omit the option.
    return Settings(_env_file=env_file)  # type: ignore[call-arg]

"""Tests for application settings that do not contact external services."""

import pytest
from pydantic import SecretStr, ValidationError

from emporio.bootstrap import load_settings
from emporio.config import PROJECT_ROOT, Settings


def isolated_settings(monkeypatch: pytest.MonkeyPatch, **values: str) -> Settings:
    """Build settings without reading the developer's environment or .env file."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(_env_file=None, **values)


def test_defaults_are_available_without_api_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = isolated_settings(monkeypatch)

    assert settings.app_name == "emporio-ai-agent"
    assert settings.llm_provider == "gemini"
    assert settings.google_api_key.get_secret_value() == ""
    assert settings.raw_data_path == PROJECT_ROOT / "data" / "raw"
    assert settings.processed_data_path == PROJECT_ROOT / "data" / "processed"


def test_environment_variables_override_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "local-emporio")
    monkeypatch.setenv("LLM_MAX_RETRIES", "4")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-secret")

    settings = Settings(_env_file=None)

    assert settings.app_name == "local-emporio"
    assert settings.llm_max_retries == 4
    assert isinstance(settings.google_api_key, SecretStr)
    assert "test-secret" not in repr(settings.google_api_key)


def test_local_bootstrap_does_not_require_provider_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)

    settings = load_settings(env_file=None)

    assert settings.google_api_key.get_secret_value() == ""


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("agent_max_iterations", 0),
        ("llm_max_retries", -1),
        ("llm_timeout_seconds", 0),
        ("llm_temperature", 2.1),
        ("rag_top_k", 0),
    ],
)
def test_invalid_configuration_is_rejected(
    monkeypatch: pytest.MonkeyPatch, field: str, value: int | float
) -> None:
    with pytest.raises(ValidationError):
        isolated_settings(monkeypatch, **{field: value})


def test_relative_paths_resolve_from_project_root(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = isolated_settings(monkeypatch, raw_data_path="custom/raw")

    assert settings.raw_data_path == (PROJECT_ROOT / "custom" / "raw").resolve()


def test_invalid_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError):
        isolated_settings(monkeypatch, llm_provider="unknown")

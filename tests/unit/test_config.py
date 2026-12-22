"""Settings tests without developer credentials or local configuration."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_qa.config import Settings


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


def test_dotenv_and_environment_precedence(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(
        "LLM_PROVIDER=local\nLLM_MODEL=original\nLLM_API_KEY=\n"
        "LLM_TIMEOUT_SECONDS=1.5\nLLM_MAX_RETRIES=0\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_MODEL", "override")
    settings = Settings()
    assert settings.llm_provider == "local"
    assert settings.llm_model == "override"
    assert settings.llm_api_key is None
    assert settings.llm_timeout_seconds == 1.5
    assert settings.llm_max_retries == 0


def test_secret_is_available_only_by_explicit_access(monkeypatch: pytest.MonkeyPatch) -> None:
    marker = "private-test-marker"
    monkeypatch.setenv("LLM_API_KEY", marker)
    settings = Settings(llm_provider="fake", llm_model="test")
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == marker
    assert marker not in repr(settings)
    assert marker not in str(settings)
    assert "llm_api_key" not in settings.model_dump()
    assert marker not in settings.model_dump_json()
    assert settings.llm_timeout_seconds == 30
    assert settings.llm_max_retries == 2

    with pytest.raises(ValidationError) as error:
        Settings()
    assert marker not in str(error.value)
    assert error.value.error_count() == 2


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("LLM_PROVIDER", " "),
        ("LLM_MODEL", ""),
        ("LLM_TIMEOUT_SECONDS", "0"),
        ("LLM_TIMEOUT_SECONDS", "inf"),
        ("LLM_TIMEOUT_SECONDS", "nan"),
        ("LLM_MAX_RETRIES", "-1"),
        ("LLM_MAX_RETRIES", "1.5"),
    ],
)
def test_invalid_environment(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("LLM_MODEL", "test")
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError, match=name.lower()):
        Settings()

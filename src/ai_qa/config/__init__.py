"""Application configuration loaded explicitly at startup."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read LLM configuration from the environment, falling back to a local .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        str_strip_whitespace=True,
        frozen=True,
    )

    llm_provider: str = Field(min_length=1)
    llm_model: str = Field(min_length=1)
    llm_api_key: SecretStr | None = Field(default=None, exclude=True, repr=False)
    llm_timeout_seconds: float = Field(default=30.0, gt=0, allow_inf_nan=False)
    llm_max_retries: int = Field(default=2, ge=0)

    @field_validator("llm_api_key", mode="before")
    @classmethod
    def empty_key_as_none(cls, value: object) -> object:
        """Allow the empty placeholder for providers without credentials."""
        return None if isinstance(value, str) and not value.strip() else value

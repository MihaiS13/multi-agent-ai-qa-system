"""Interface for adapters configured with a model and request limits."""

from typing import Protocol

from pydantic import BaseModel

from ai_qa.config import Settings

from .errors import ConfigurationError
from .models import AssistantMessage, LLMRequest, LLMResponse, Text, ToolDefinition


def revalidate_request(
    request: LLMRequest, tools: list[ToolDefinition] | None = None
) -> tuple[LLMRequest, list[ToolDefinition]]:
    """Rebuild the current history and tools before sending either to a provider."""
    # Passing existing model instances directly can skip nested validation.
    checked_request = LLMRequest.model_validate(request.model_dump(round_trip=True))
    checked_tools = [
        ToolDefinition.model_validate(tool.model_dump(round_trip=True)) for tool in tools or []
    ]
    return checked_request, checked_tools


class LLMProvider(Protocol):
    """Adapters must use revalidate_request before each external API request.

    Enforce timeouts and bounded retries and propagate terminal failures.
    """

    def generate_text(self, request: LLMRequest) -> LLMResponse[Text]:
        """Return generated text, preserving its formatting."""
        ...

    def generate_structured[T: BaseModel](
        self, request: LLMRequest, schema: type[T]
    ) -> LLMResponse[T]:
        """Validate the generated output against the requested model."""
        ...

    def generate_with_tools(
        self, request: LLMRequest, tools: list[ToolDefinition]
    ) -> LLMResponse[AssistantMessage]:
        """Return an assistant turn without executing proposals or retaining history."""
        ...


def create_provider(settings: Settings) -> LLMProvider:
    """Construct only the requested provider."""
    if settings.llm_provider.casefold() == "gemini":
        from .gemini import GeminiProvider

        return GeminiProvider(settings)
    raise ConfigurationError("Unsupported LLM_PROVIDER. Expected gemini.")

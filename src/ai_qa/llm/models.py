"""Validated inputs and outputs shared by provider adapters."""

from typing import Annotated, Literal, Self

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
    model_validator,
)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Text = Annotated[str, Field(pattern=r"\S")]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class ToolDefinition(_Contract):
    """A tool offered to the model with its JSON input schema."""

    name: Name
    description: Text
    input_schema: dict[str, JsonValue] = Field(min_length=1)

    @field_validator("input_schema")
    @classmethod
    def check_schema(cls, schema: dict[str, JsonValue]) -> dict[str, JsonValue]:
        """Check Draft 2020-12 syntax and the object-based arguments contract."""
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as exc:
            location = exc.json_path
            raise ValueError(f"Invalid Draft 2020-12 tool schema at {location}") from exc

        kind = schema.get("type", "object")
        if kind != "object" and not (isinstance(kind, list) and "object" in kind):
            raise ValueError("Tool inputs must accept an object")
        return schema


class ToolCall(_Contract):
    """Proposed arguments that still require authorization and schema validation."""

    name: Name
    arguments: dict[str, JsonValue]
    call_id: Name


class SystemMessage(_Contract):
    role: Literal["system"] = "system"
    content: Text


class UserMessage(_Contract):
    role: Literal["user"] = "user"
    content: Text


class AssistantMessage(_Contract):
    """A reply that can be appended directly to the conversation."""

    role: Literal["assistant"] = "assistant"
    content: Text | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    continuation: Text | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def check_reply(self) -> Self:
        if self.content is None and not self.tool_calls:
            raise ValueError("An assistant reply requires content or tool calls")
        if len({call.call_id for call in self.tool_calls}) != len(self.tool_calls):
            raise ValueError("Duplicate tool call ID in reply")
        return self


class ToolResultMessage(_Contract):
    role: Literal["tool"] = "tool"
    call_id: Name
    content: JsonValue


Message = Annotated[
    SystemMessage | UserMessage | AssistantMessage | ToolResultMessage, Field(discriminator="role")
]


class LLMRequest(_Contract):
    """An ordered history ready for the next generation."""

    messages: list[Message] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def expand_prompt(cls, data: object) -> object:
        """Accept prompt shorthand only when no explicit history is supplied."""
        if not isinstance(data, dict) or "prompt" not in data or "messages" in data:
            return data
        fields = data.copy()
        system = fields.pop("system_prompt", None)
        messages = [] if system is None else [{"role": "system", "content": system}]
        messages.append({"role": "user", "content": fields.pop("prompt")})
        return {**fields, "messages": messages}

    @model_validator(mode="after")
    def check_results(self) -> Self:
        seen: set[str] = set()
        pending: set[str] = set()
        for message in self.messages:
            if isinstance(message, ToolResultMessage):
                if message.call_id not in pending:
                    raise ValueError("Tool result must match an outstanding call")
                pending.remove(message.call_id)
            elif pending:
                raise ValueError("Resolve all tool calls before another turn")
            elif isinstance(message, AssistantMessage):
                for call in message.tool_calls:
                    if call.call_id in seen:
                        raise ValueError("Reused tool call ID")
                    seen.add(call.call_id)
                    pending.add(call.call_id)
        if pending:
            raise ValueError("Missing tool results")
        return self


class TokenUsage(_Contract):
    """Only include counts reported by the provider."""

    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def require_count(self) -> Self:
        counts = (self.input_tokens, self.output_tokens, self.total_tokens)
        if all(count is None for count in counts):
            raise ValueError("Provide at least one token count or omit usage")
        return self


class LLMResponse[T](_Contract):
    """Typed result with common metadata and optional usage."""

    output: T
    provider: Name
    model: Name
    request_id: Name | None = None
    response_id: Name | None = None
    finish_reason: Name | None = None
    usage: TokenUsage | None = None

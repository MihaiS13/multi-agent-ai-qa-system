"""Synchronous Google Gemini Developer API adapter."""

from collections.abc import Callable
from math import ceil
from time import sleep
from uuid import uuid4

import httpx2
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from ai_qa.config import Settings

from .errors import (
    AccessDeniedError,
    AuthenticationError,
    ConfigurationError,
    ProviderError,
    RateLimitError,
    RequestTimeoutError,
    ResponseError,
    TimeoutCategory,
    TransientError,
    UnsupportedRequestError,
)
from .models import (
    AssistantMessage,
    LLMRequest,
    LLMResponse,
    SystemMessage,
    Text,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    ToolResultMessage,
    UserMessage,
)
from .provider import revalidate_request


def _translate(error: errors.APIError) -> ProviderError:
    code = error.code
    if code == 401 or "API_KEY_INVALID" in str(error.details):
        return AuthenticationError("Invalid Gemini credentials")
    if code == 403:
        return AccessDeniedError("Gemini access denied")
    if code == 429:
        return RateLimitError("Gemini rate or quota limit reached")
    if code in (408, 504):
        timeout = RequestTimeoutError("Gemini request timed out")
        timeout.category = TimeoutCategory.SERVER
        return timeout
    if code in (500, 502, 503):
        return TransientError("Gemini service temporarily unavailable")
    if code in (400, 404, 422, 501):
        return UnsupportedRequestError("Gemini rejected the model, schema or request")
    return ProviderError("Gemini API request failed")


_TIMEOUTS = {
    httpx2.ConnectTimeout: TimeoutCategory.CONNECT,
    httpx2.ReadTimeout: TimeoutCategory.READ,
    httpx2.WriteTimeout: TimeoutCategory.WRITE,
    httpx2.PoolTimeout: TimeoutCategory.POOL,
}


def _sdk_call[**P, T](invoke: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """Translate SDK failures without attaching raw exception context."""
    try:
        return invoke(*args, **kwargs)
    except errors.APIError as exc:
        failure = _translate(exc)
        if type(exc.code) is int and 100 <= exc.code <= 599:
            failure.http_status = exc.code
    except (TimeoutError, httpx2.TimeoutException) as exc:
        failure = RequestTimeoutError("Gemini request timed out")
        failure.category = _TIMEOUTS.get(type(exc), TimeoutCategory.UNKNOWN)
    except ConnectionError, httpx2.NetworkError, httpx2.RemoteProtocolError:
        failure = TransientError("Gemini connection failed")
    except ValidationError:
        failure = ResponseError("Invalid Gemini response")
    except ValueError, TypeError:
        failure = UnsupportedRequestError("Unsupported Gemini request")
    except httpx2.HTTPError as exc:
        failure = ProviderError("Gemini transport failed")
        if isinstance(exc, httpx2.HTTPStatusError):
            failure.http_status = exc.response.status_code
    raise failure


def _reply(content: types.Content, ids: list[str] | None = None) -> AssistantMessage:
    """Project supported parts while retaining the original signed turn for replay."""
    text = []
    calls = []
    for part in content.parts or []:
        if part.model_dump(
            exclude_none=True,
            exclude={"text", "function_call", "thought", "thought_signature", "part_metadata"},
        ):
            raise ResponseError("Unsupported Gemini response part")
        if part.text and not part.thought:
            text.append(part.text)
        if call := part.function_call:
            if call.partial_args is not None or call.will_continue is not None:
                raise ResponseError("Partial function calls are unsupported")
            if call.id is None and ids is not None and len(calls) >= len(ids):
                raise ResponseError("Mismatched continuation")
            call_id = call.id
            if call_id is None:
                call_id = ids[len(calls)] if ids is not None else uuid4().hex
            calls.append(ToolCall(call_id=call_id, name=call.name, arguments=call.args or {}))
    return AssistantMessage(
        content="".join(text) or None,
        tool_calls=calls,
        continuation=content.model_dump_json(exclude_none=True),
    )


def _replay(message: AssistantMessage) -> types.Content:
    if message.continuation is None:
        if message.tool_calls:
            raise UnsupportedRequestError(
                "Gemini tool history requires the original assistant turn"
            )
        return types.Content(role="model", parts=[types.Part(text=message.content)])
    original = types.Content.model_validate_json(message.continuation)
    ids = [call.call_id for call in message.tool_calls]
    projected = _reply(original, ids)
    if (
        original.role != "model"
        or projected.content != message.content
        or projected.tool_calls != message.tool_calls
    ):
        raise UnsupportedRequestError("Gemini continuation does not match the assistant turn")
    return original


def _check_tool_schema(schema: dict) -> None:
    """Reject combinations that Gemini can ignore or interpret more loosely."""
    if "oneOf" in schema or "allOf" in schema or ("anyOf" in schema and "type" in schema):
        raise UnsupportedRequestError("Unsupported Gemini tool schema composition")
    # Draft 2020-12 schema maps (including legacy definitions and schema
    # dependencies). Map keys and annotation values are data, not schemas.
    for key in (
        "properties",
        "patternProperties",
        "dependentSchemas",
        "$defs",
        "definitions",
        "dependencies",
    ):
        for child in schema.get(key, {}).values():
            if isinstance(child, dict):
                _check_tool_schema(child)
    for key in (
        "items",
        "additionalProperties",
        "contains",
        "propertyNames",
        "not",
        "if",
        "then",
        "else",
        "unevaluatedItems",
        "unevaluatedProperties",
        "contentSchema",
    ):
        if isinstance(child := schema.get(key), dict):
            _check_tool_schema(child)
    # allOf and oneOf already fail at their parent, regardless of their branches.
    for key in ("anyOf", "prefixItems"):
        for child in schema.get(key, []):
            if isinstance(child, dict):
                _check_tool_schema(child)


def _payload(
    request: LLMRequest, tools: list[ToolDefinition], schema: type[BaseModel] | None
) -> tuple[list[types.Content], types.GenerateContentConfig]:
    contents = []
    instructions = []
    pending = {}
    results = {}
    for message in request.messages:
        if isinstance(message, SystemMessage):
            if contents:
                raise UnsupportedRequestError(
                    "Gemini system instructions must precede the conversation"
                )
            instructions.append(types.Part(text=message.content))
        elif isinstance(message, UserMessage):
            contents.append(types.Content(role="user", parts=[types.Part(text=message.content)]))
        elif isinstance(message, AssistantMessage):
            original = _replay(message)
            contents.append(original)
            functions = [p.function_call for p in original.parts or [] if p.function_call]
            pending = dict(zip((c.call_id for c in message.tool_calls), functions, strict=True))
        elif isinstance(message, ToolResultMessage):
            call = pending[message.call_id]
            data = message.content
            results[message.call_id] = types.Part(
                function_response=types.FunctionResponse(
                    name=call.name,
                    id=call.id,
                    response=data if isinstance(data, dict) else {"result": data},
                )
            )
            if len(results) == len(pending):
                # The API also correlates by position when parallel calls have no wire IDs.
                contents.append(types.Content(role="user", parts=[results[k] for k in pending]))
                results.clear()
    if not contents:
        raise UnsupportedRequestError("Gemini requires conversation content")
    config = types.GenerateContentConfig(
        system_instruction=types.Content(parts=instructions) if instructions else None,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        automatic_continuation=False,
    )
    if schema is not None:
        config.response_mime_type = "application/json"
        config.response_json_schema = schema.model_json_schema()
    if tools:
        if len({tool.name for tool in tools}) != len(tools):
            raise UnsupportedRequestError("Gemini function names must be unique")
        for tool in tools:
            _check_tool_schema(tool.input_schema)
        config.tools = [
            types.Tool(
                function_declarations=[
                    types.FunctionDeclaration(
                        name=t.name,
                        description=t.description,
                        parameters_json_schema=t.input_schema,
                    )
                    for t in tools
                ]
            )
        ]
    return contents, config


def _metadata(response: types.GenerateContentResponse, model: str) -> dict:
    usage = response.usage_metadata
    counts = None
    if usage and any(
        x is not None
        for x in (usage.prompt_token_count, usage.candidates_token_count, usage.total_token_count)
    ):
        counts = TokenUsage(
            input_tokens=usage.prompt_token_count,
            output_tokens=usage.candidates_token_count,
            total_tokens=usage.total_token_count,
        )
    headers = response.sdk_http_response.headers if response.sdk_http_response else {}
    reason = response.candidates[0].finish_reason
    return dict(
        provider="gemini",
        model=response.model_version or model,
        request_id=(headers or {}).get("x-request-id"),
        response_id=response.response_id,
        finish_reason=reason.value,
        usage=counts,
    )


class GeminiProvider:
    """Use one SDK attempt per validated request. Injected clients are caller-owned."""

    def __init__(self, settings: Settings, *, client: genai.Client | None = None) -> None:
        if settings.llm_provider.casefold() != "gemini":
            raise ConfigurationError("Expected LLM_PROVIDER=gemini")
        self._settings = settings
        self.last_attempts = 0
        self._http_options = types.HttpOptions(
            timeout=ceil(settings.llm_timeout_seconds * 1000),
            retry_options=types.HttpRetryOptions(attempts=1),
        )
        self._owned = client is None
        if client is None:
            if not settings.llm_api_key:
                raise AuthenticationError("Gemini requires LLM_API_KEY")
            try:
                client = genai.Client(
                    api_key=settings.llm_api_key.get_secret_value(),
                    enterprise=False,
                    http_options=self._http_options,
                )
            except ValueError, TypeError, OSError:
                raise ConfigurationError("Cannot initialize Gemini client") from None
        self._client = client

    def close(self) -> None:
        """Release the SDK client created by this provider."""
        if self._owned:
            self._client.close()

    def model_supports_generation(self) -> bool | None:
        """Look up advertised generation support once, without submitting content."""
        self.last_attempts = 0
        config = types.GetModelConfig(http_options=self._http_options)
        self.last_attempts += 1
        model = _sdk_call(self._client.models.get, model=self._settings.llm_model, config=config)
        if not model or not model.name:
            raise ResponseError("Missing Gemini model metadata")
        if model.supported_actions is None:
            return None
        return "generateContent" in model.supported_actions

    def generate_text(self, request: LLMRequest) -> LLMResponse[Text]:
        return self._generate(request)

    def generate_structured[T: BaseModel](
        self, request: LLMRequest, schema: type[T]
    ) -> LLMResponse[T]:
        return self._generate(request, schema=schema)

    def generate_with_tools(
        self, request: LLMRequest, tools: list[ToolDefinition]
    ) -> LLMResponse[AssistantMessage]:
        return self._generate(request, tools=tools)

    def _generate(
        self,
        request: LLMRequest,
        *,
        schema: type[BaseModel] | None = None,
        tools: list[ToolDefinition] | None = None,
    ) -> LLMResponse:
        self.last_attempts = 0
        for attempt in range(self._settings.llm_max_retries + 1):
            try:
                checked, definitions = revalidate_request(request, tools)
                contents, config = _payload(checked, definitions, schema)
                config.http_options = self._http_options
            except ValueError, TypeError, ResponseError:
                raise UnsupportedRequestError("Invalid Gemini request or continuation") from None
            try:
                self.last_attempts += 1
                response = _sdk_call(
                    self._client.models.generate_content,
                    model=self._settings.llm_model,
                    contents=contents,
                    config=config,
                )
            except TransientError:
                if attempt == self._settings.llm_max_retries:
                    raise
                sleep(0.5 * 2 ** min(attempt, 4))
            else:
                break

        if not response or not response.candidates or not response.candidates[0].content:
            raise ResponseError("Gemini returned no content")
        candidate = response.candidates[0]
        if candidate.finish_reason != types.FinishReason.STOP:
            raise ResponseError("Gemini generation blocked or incomplete")
        try:
            content = candidate.content.model_copy(update={"role": "model"})
            reply = _reply(content)
            metadata = _metadata(response, self._settings.llm_model)
            if tools is not None:
                return LLMResponse[AssistantMessage](output=reply, **metadata)
            if reply.tool_calls or reply.content is None:
                raise ResponseError("Expected a text response")
            if schema is not None:
                return LLMResponse[schema](
                    output=schema.model_validate_json(reply.content), **metadata
                )
            return LLMResponse[Text](output=reply.content, **metadata)
        except ValueError, TypeError:
            raise ResponseError("Invalid Gemini output or metadata") from None

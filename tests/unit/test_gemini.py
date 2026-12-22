"""Offline Gemini adapter tests. No developer settings or external services."""

import json
from unittest.mock import Mock, call, patch

import httpx2
import pytest
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, Field

from ai_qa.config import Settings
from ai_qa.llm import (
    AssistantMessage,
    LLMRequest,
    SystemMessage,
    ToolCall,
    ToolDefinition,
    ToolResultMessage,
    UserMessage,
    create_provider,
    revalidate_request,
)
from ai_qa.llm.errors import (
    AccessDeniedError,
    AuthenticationError,
    ConfigurationError,
    ProviderError,
    RateLimitError,
    RequestTimeoutError,
    ResponseError,
    TransientError,
    UnsupportedRequestError,
)
from ai_qa.llm.gemini import GeminiProvider


class Answer(BaseModel):
    answer: int


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    return Settings(
        _env_file=None,
        llm_provider="gemini",
        llm_model="test-model",
        llm_timeout_seconds=1.25,
        llm_max_retries=2,
    )


@pytest.fixture
def sdk() -> Mock:
    return Mock()


@pytest.fixture
def provider(settings: Settings, sdk: Mock) -> GeminiProvider:
    return GeminiProvider(settings, client=sdk)


@pytest.fixture
def tool() -> ToolDefinition:
    return ToolDefinition(name="lookup", description="Find", input_schema={"type": "object"})


def response(*parts: types.Part, **kwargs) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(role="model", parts=list(parts)), finish_reason="STOP"
            )
        ],
        **kwargs,
    )


def test_factory(settings: Settings) -> None:
    with pytest.raises(AuthenticationError):
        create_provider(settings)
    other = settings.model_copy(update={"llm_provider": "other"})
    with pytest.raises(ConfigurationError):
        create_provider(other)
    with pytest.raises(ConfigurationError):
        GeminiProvider(other)
    configured = Settings(
        _env_file=None,
        llm_provider="gemini",
        llm_model="fake",
        llm_api_key="test-marker",
        llm_timeout_seconds=1.25,
    )
    with patch("ai_qa.llm.gemini.genai.Client") as constructor:
        adapter = create_provider(configured)
        assert isinstance(adapter, GeminiProvider)
        assert "test-marker" not in repr(adapter)
        options = constructor.call_args.kwargs["http_options"]
        assert options.timeout == 1250
        assert options.retry_options.attempts == 1
        adapter.close()
        constructor.return_value.close.assert_called_once()
        constructor.side_effect = ValueError("test-marker")
        with pytest.raises(ConfigurationError) as error:
            create_provider(configured)
        assert "test-marker" not in str(error.value)


def test_text_and_metadata(provider: GeminiProvider, sdk: Mock) -> None:
    sdk.models.generate_content.return_value = response(
        types.Part(text="hidden", thought=True),
        types.Part(text=" Hello"),
        types.Part(text="!"),
        model_version="test-version",
        response_id="response",
        sdk_http_response=types.HttpResponse(headers={"x-request-id": "request"}),
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=1, candidates_token_count=2, total_token_count=5
        ),
    )
    result = provider.generate_text(LLMRequest(prompt="hi", system_prompt="system"))
    assert result.output == " Hello!"
    assert result.response_id == "response"
    assert (result.model, result.provider, result.finish_reason, result.request_id) == (
        "test-version",
        "gemini",
        "STOP",
        "request",
    )
    assert result.usage.model_dump() == {"input_tokens": 1, "output_tokens": 2, "total_tokens": 5}
    args = sdk.models.generate_content.call_args.kwargs
    assert args["model"] == "test-model"
    assert args["config"].system_instruction.parts[0].text == "system"
    assert args["config"].automatic_function_calling.disable
    assert args["config"].automatic_continuation is False
    assert args["contents"][0].role == "user"


def test_structured(provider: GeminiProvider, sdk: Mock) -> None:
    sdk.models.generate_content.return_value = response(types.Part(text='{"answer":42}'))
    result = provider.generate_structured(LLMRequest(prompt="question"), Answer)
    assert result.output == Answer(answer=42)
    assert result.usage is result.request_id is None
    assert result.model == "test-model"
    config = sdk.models.generate_content.call_args.kwargs["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == Answer.model_json_schema()


def test_local_constraint_is_enforced(provider: GeminiProvider, sdk: Mock) -> None:
    class Label(BaseModel):
        value: str = Field(pattern="^[A-Z]+$")

    sdk.models.generate_content.return_value = response(types.Part(text='{"value":"wrong"}'))
    with pytest.raises(ResponseError):
        provider.generate_structured(LLMRequest(prompt="label"), Label)
    sdk.models.generate_content.assert_called_once()


def test_tool_schema_dialect(provider: GeminiProvider, sdk: Mock) -> None:
    tool = ToolDefinition(
        name="lookup",
        description="Find",
        input_schema={
            "type": "object",
            "properties": {
                "terms": {
                    "type": "array",
                    "items": {"anyOf": [{"type": "string"}, {"oneOf": [{"type": "number"}]}]},
                }
            },
        },
    )
    with pytest.raises(UnsupportedRequestError, match="composition"):
        provider.generate_with_tools(LLMRequest(prompt="lookup"), [tool])
    sdk.models.generate_content.assert_not_called()


@pytest.mark.parametrize(
    "keyword",
    ["patternProperties", "dependentSchemas", "properties", "$defs", "definitions", "dependencies"],
)
def test_schema_maps_reject_nested_all_of(
    provider: GeminiProvider, sdk: Mock, keyword: str
) -> None:
    schema = {"type": "object", keyword: {"x": {"allOf": [{"type": "string"}]}}}
    tool = ToolDefinition(name="lookup", description="Find", input_schema=schema)
    with pytest.raises(UnsupportedRequestError, match="composition"):
        provider.generate_with_tools(LLMRequest(prompt="lookup"), [tool])
    sdk.models.generate_content.assert_not_called()


@pytest.mark.parametrize(
    "keyword",
    [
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
    ],
)
def test_nested_schema_positions_reject_typed_any_of(
    provider: GeminiProvider, sdk: Mock, keyword: str
) -> None:
    invalid = {"type": "string", "anyOf": [{"minLength": 1}]}
    schema = {"properties": {"x": {"prefixItems": [{keyword: invalid}]}}}
    tool = ToolDefinition(name="lookup", description="Find", input_schema=schema)
    with pytest.raises(UnsupportedRequestError, match="composition"):
        provider.generate_with_tools(LLMRequest(prompt="lookup"), [tool])
    sdk.models.generate_content.assert_not_called()


def test_supported_schema_preserves_keyword_like_data(provider: GeminiProvider, sdk: Mock) -> None:
    data = {"allOf": 1, "oneOf": "data", "anyOf": [], "type": "label"}
    schema = {
        "type": "object",
        "properties": {
            "allOf": {"anyOf": [{"type": "string"}, {"type": "number"}]},
            "oneOf": {"default": data, "examples": [data], "enum": [data]},
            "anyOf": {"const": data},
            "type": True,
        },
        "patternProperties": {"^item": {"items": {"type": "integer"}}},
        "dependentSchemas": {"oneOf": {"required": ["allOf"]}},
        "additionalProperties": False,
    }
    tool = ToolDefinition(name="lookup", description="Find", input_schema=schema)
    sdk.models.generate_content.return_value = response(types.Part(text="ok"))
    provider.generate_with_tools(LLMRequest(prompt="lookup"), [tool])
    config = sdk.models.generate_content.call_args.kwargs["config"]
    assert config.tools[0].function_declarations[0].parameters_json_schema == schema


def test_content_without_finish_reason_is_incomplete(provider: GeminiProvider, sdk: Mock) -> None:
    sdk.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(parts=[types.Part(text="partial")]))]
    )
    with pytest.raises(ResponseError, match="incomplete"):
        provider.generate_text(LLMRequest(prompt="test"))
    sdk.models.generate_content.assert_called_once()


@pytest.mark.parametrize(
    "bad",
    [
        None,
        types.GenerateContentResponse(),
        response(),
        response(types.Part(text="bad")),
        response(types.Part(text='{"answer":[]}')),
        response(types.Part(text="{}")),
        response(types.Part(function_call=types.FunctionCall(name="unexpected"))),
        response(types.Part(inline_data=types.Blob(data=b"bad"))),
        types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    finish_reason="MAX_TOKENS",
                    content=types.Content(parts=[types.Part(text='{"answer":1}')]),
                )
            ]
        ),
    ],
)
def test_bad_output(provider: GeminiProvider, sdk: Mock, bad: object) -> None:
    sdk.models.generate_content.return_value = bad
    with pytest.raises(ResponseError):
        provider.generate_structured(LLMRequest(prompt="test"), Answer)
    sdk.models.generate_content.assert_called_once()


def test_parallel_and_follow_up(provider: GeminiProvider, sdk: Mock, tool: ToolDefinition) -> None:
    first = response(
        types.Part(text="Checking", thought_signature=b"\xfftext"),
        types.Part(
            function_call=types.FunctionCall(name="lookup", id="a", args={"i": 1}),
            thought_signature=b"\xffcall",
        ),
        types.Part(function_call=types.FunctionCall(name="lookup", args={"i": 2})),
    )
    second = response(
        types.Part(
            function_call=types.FunctionCall(name="lookup", id="b"), thought_signature=b"second"
        )
    )
    sdk.models.generate_content.side_effect = [first, second, response(types.Part(text="done"))]
    history = [UserMessage(content="find")]
    reply = provider.generate_with_tools(LLMRequest(messages=history), [tool]).output
    assert reply.content == "Checking"
    assert reply.tool_calls[0].call_id == "a"
    local_id = reply.tool_calls[1].call_id
    assert local_id and local_id != "a"
    history.extend(
        [
            reply,
            ToolResultMessage(call_id=local_id, content=2),
            ToolResultMessage(call_id="a", content={"value": 1}),
        ]
    )
    restored = LLMRequest.model_validate_json(LLMRequest(messages=history).model_dump_json())
    follow = provider.generate_with_tools(restored, [tool]).output
    history.extend([follow, ToolResultMessage(call_id="b", content="yes")])
    final = provider.generate_with_tools(LLMRequest(messages=history), [tool]).output
    assert final.content == "done" and not final.tool_calls
    args = sdk.models.generate_content.call_args.kwargs
    assert (
        args["config"].tools[0].function_declarations[0].parameters_json_schema == tool.input_schema
    )
    turns = args["contents"]
    assert [t.role for t in turns] == ["user", "model", "user", "model", "user"]
    assert turns[1] == first.candidates[0].content
    assert turns[3] == second.candidates[0].content
    a, b = [p.function_response for p in turns[2].parts]
    assert (a.name, a.id, a.response) == ("lookup", "a", {"value": 1})
    assert (b.name, b.id, b.response) == ("lookup", None, {"result": 2})
    assert turns[4].parts[0].function_response.id == "b"


def test_inconsistent_history(provider: GeminiProvider, sdk: Mock) -> None:
    reply = AssistantMessage(tool_calls=[ToolCall(name="lookup", call_id="a", arguments={})])
    history = [reply, ToolResultMessage(call_id="a", content=1)]
    for continuation in (None, "bad", '{"role":"model","parts":[{"text":"different"}]}'):
        reply.continuation = continuation
        with pytest.raises(UnsupportedRequestError):
            provider.generate_text(LLMRequest(messages=history))
    sdk.models.generate_content.assert_not_called()


@pytest.mark.parametrize(
    ("code", "error"),
    [
        (400, UnsupportedRequestError),
        (401, AuthenticationError),
        (403, AccessDeniedError),
        (404, UnsupportedRequestError),
        (501, UnsupportedRequestError),
        (409, ProviderError),
    ],
)
def test_permanent_failure(
    provider: GeminiProvider,
    sdk: Mock,
    code: int,
    error: type[Exception],
    caplog: pytest.LogCaptureFixture,
) -> None:
    sdk.models.generate_content.side_effect = errors.APIError(
        code, {"error": {"message": "private"}}
    )
    with pytest.raises(error) as caught:
        provider.generate_text(LLMRequest(prompt="private"))
    assert "private" not in str(caught.value) + caplog.text
    assert caught.value.__context__ is None
    sdk.models.generate_content.assert_called_once()


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (errors.APIError(429, {}), RateLimitError),
        (errors.APIError(503, {}), TransientError),
        (errors.APIError(504, {}), RequestTimeoutError),
        (httpx2.ReadTimeout("timeout"), RequestTimeoutError),
        (httpx2.ConnectError("network"), TransientError),
    ],
)
def test_bounded_retries(
    provider: GeminiProvider, sdk: Mock, failure: Exception, error: type[Exception]
) -> None:
    sdk.models.generate_content.side_effect = failure
    with patch("ai_qa.llm.gemini.sleep") as delay, pytest.raises(error):
        provider.generate_text(LLMRequest(prompt="test"))
    assert sdk.models.generate_content.call_count == 3
    assert delay.call_args_list == [call(0.5), call(1.0)]


def test_checked_copies_each_attempt(
    provider: GeminiProvider, sdk: Mock, tool: ToolDefinition
) -> None:
    req = LLMRequest(prompt="original")
    sdk.models.generate_content.side_effect = [
        errors.APIError(500, {}),
        response(types.Part(text="ok")),
    ]
    copies = [
        (LLMRequest(prompt=name), [tool.model_copy(update={"name": name})])
        for name in ("first", "second")
    ]
    with (
        patch("ai_qa.llm.gemini.revalidate_request", side_effect=copies) as check,
        patch("ai_qa.llm.gemini.sleep"),
    ):
        assert provider.generate_with_tools(req, [tool]).output.content == "ok"
    assert check.call_args_list == [call(req, [tool]), call(req, [tool])]
    for attempt, name in zip(
        sdk.models.generate_content.call_args_list, ("first", "second"), strict=True
    ):
        assert attempt.kwargs["contents"][0].parts[0].text == name
        assert attempt.kwargs["config"].tools[0].function_declarations[0].name == name


def test_mutations_block_sdk(provider: GeminiProvider, sdk: Mock, tool: ToolDefinition) -> None:
    req = LLMRequest(prompt="test")
    tool.input_schema["type"] = "bogus"
    with pytest.raises(UnsupportedRequestError):
        provider.generate_with_tools(req, [tool])
    req.messages.clear()
    with pytest.raises(UnsupportedRequestError):
        provider.generate_structured(req, Answer)
    sdk.models.generate_content.assert_not_called()
    req = LLMRequest(prompt="test")
    sdk.models.generate_content.side_effect = errors.APIError(503, {})
    with (
        patch("ai_qa.llm.gemini.sleep", side_effect=lambda _: req.messages.clear()),
        pytest.raises(UnsupportedRequestError),
    ):
        provider.generate_text(req)
    sdk.models.generate_content.assert_called_once()


def test_history_constraints(provider: GeminiProvider, sdk: Mock, tool: ToolDefinition) -> None:
    system = SystemMessage(content="system")
    user = UserMessage(content="hi")
    for history in ([system], [user, system]):
        with pytest.raises(UnsupportedRequestError):
            provider.generate_text(LLMRequest(messages=history))
    with pytest.raises(UnsupportedRequestError):
        provider.generate_with_tools(LLMRequest(prompt="hi"), [tool, tool])
    sdk.models.generate_content.assert_not_called()
    sdk.models.generate_content.return_value = response(types.Part(text="ok"))
    provider.generate_text(LLMRequest(messages=[user, AssistantMessage(content="yes"), user]))
    assert sdk.models.generate_content.call_args.kwargs["contents"][1].parts[0].text == "yes"


def test_partial_or_mismatched_calls(provider: GeminiProvider, sdk: Mock) -> None:
    sdk.models.generate_content.return_value = response(
        types.Part(function_call=types.FunctionCall(name="lookup", will_continue=True))
    )
    with pytest.raises(ResponseError):
        provider.generate_with_tools(LLMRequest(prompt="hi"), [])
    fake = types.Content(
        role="model", parts=[types.Part(function_call=types.FunctionCall(name="lookup"))]
    )
    with pytest.raises(UnsupportedRequestError):
        provider.generate_text(
            LLMRequest(
                messages=[AssistantMessage(content="hi", continuation=fake.model_dump_json())]
            )
        )
    sdk.models.generate_content.assert_called_once()


def test_sdk_failures(provider: GeminiProvider, sdk: Mock) -> None:
    req = LLMRequest(prompt="test")
    sdk.models.generate_content.side_effect = ValueError("private")
    with pytest.raises(UnsupportedRequestError):
        provider.generate_text(req)
    sdk.models.generate_content.side_effect = lambda **kwargs: Answer.model_validate({})
    with pytest.raises(ResponseError):
        provider.generate_text(req)
    sdk.models.generate_content.side_effect = errors.APIError(
        400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}}
    )
    with pytest.raises(AuthenticationError):
        provider.generate_text(req)
    sdk.models.generate_content.side_effect = httpx2.UnsupportedProtocol("private")
    with pytest.raises(ProviderError, match="transport failed"):
        provider.generate_text(req)
    assert sdk.models.generate_content.call_count == 4


def test_real_sdk_offline_transport(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tool: ToolDefinition
) -> None:
    """Inspect actual SDK serialization with a local transport that cannot issue HTTP."""
    monkeypatch.setenv("GOOGLE_GENAI_HTTP_CLIENT", "httpx2")
    bodies = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        bodies.append(json.loads(request.content))
        if len(bodies) == 1:
            return httpx2.Response(503, json={"error": {"code": 503, "message": "busy"}})
        if len(bodies) == 2:
            return httpx2.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {
                                        "functionCall": {
                                            "id": "a",
                                            "name": "lookup",
                                            "args": {"x": 1},
                                        },
                                        "thoughtSignature": "YWJj",
                                    }
                                ],
                            },
                            "finishReason": "STOP",
                        }
                    ]
                },
            )
        return httpx2.Response(
            200,
            json={
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"text": "ok"}]},
                        "finishReason": "STOP",
                    }
                ]
            },
        )

    with (
        httpx2.Client(transport=httpx2.MockTransport(handle)) as http,
        genai.Client(
            api_key="offline-marker",
            enterprise=False,
            http_options=types.HttpOptions(httpx_client=http),
        ) as client,
        patch("ai_qa.llm.gemini.sleep"),
        patch("ai_qa.llm.gemini.revalidate_request", wraps=revalidate_request) as check,
    ):
        adapter = GeminiProvider(settings, client=client)
        req = LLMRequest(prompt="ping")
        turn = adapter.generate_with_tools(req, [tool]).output
        follow = LLMRequest(
            messages=[*req.messages, turn, ToolResultMessage(call_id="a", content=1)]
        )
        result = adapter.generate_with_tools(follow, [tool])
    assert result.output.content == "ok"
    assert len(bodies) == check.call_count == 3
    assert bodies[0]["contents"] == [{"role": "user", "parts": [{"text": "ping"}]}]
    assert bodies[2]["contents"][1]["parts"][0]["thoughtSignature"] == "YWJj"
    assert bodies[2]["contents"][2]["parts"][0]["functionResponse"]["id"] == "a"

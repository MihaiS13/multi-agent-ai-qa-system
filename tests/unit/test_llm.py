"""Exercise the provider contract entirely in memory."""

import pytest
from pydantic import BaseModel, ValidationError

from ai_qa.llm import (
    AssistantMessage,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    SystemMessage,
    TokenUsage,
    ToolCall,
    ToolDefinition,
    ToolResultMessage,
    UserMessage,
    revalidate_request,
)
from ai_qa.llm.models import Text


class Answer(BaseModel):
    answer: int


class FakeProvider:
    """Echo the prompt as a simulated model completion."""

    def generate_text(self, request: LLMRequest) -> LLMResponse[Text]:
        last = request.messages[-1]
        assert isinstance(last, UserMessage)
        return LLMResponse[Text](
            output=last.content,
            provider="fake",
            model="echo",
            request_id="r1",
            usage=TokenUsage(input_tokens=1, output_tokens=1),
        )

    def generate_structured[T: BaseModel](
        self, request: LLMRequest, schema: type[T]
    ) -> LLMResponse[T]:
        last = request.messages[-1]
        assert isinstance(last, UserMessage)
        return LLMResponse[schema](
            output=schema.model_validate_json(last.content), provider="fake", model="echo"
        )

    def generate_with_tools(
        self, request: LLMRequest, tools: list[ToolDefinition]
    ) -> LLMResponse[AssistantMessage]:
        last = request.messages[-1]
        assert isinstance(last, UserMessage | ToolResultMessage)
        assert isinstance(last.content, str)
        if not tools or isinstance(last, ToolResultMessage) and last.call_id == "c2":
            reply = AssistantMessage(content=last.content)
        else:
            call = ToolCall(
                name=tools[0].name,
                arguments={"query": last.content},
                call_id="c1" if isinstance(last, UserMessage) else "c2",
            )
            reply = AssistantMessage(tool_calls=[call])
        return LLMResponse[AssistantMessage](output=reply, provider="fake", model="echo")


@pytest.fixture
def provider() -> LLMProvider:
    return FakeProvider()


def test_text_and_metadata(provider: LLMProvider) -> None:
    result = provider.generate_text(LLMRequest(prompt=" hello\n", system_prompt="Echo"))
    assert result.output == " hello\n"
    assert (result.provider, result.model, result.request_id) == ("fake", "echo", "r1")
    assert result.usage == TokenUsage(input_tokens=1, output_tokens=1)
    assert result.usage is not None
    assert result.usage.total_tokens is None


def test_structured_output(provider: LLMProvider) -> None:
    result = provider.generate_structured(LLMRequest(prompt='{"answer":42}'), Answer)
    assert result.output == Answer(answer=42)
    assert result.usage is None
    with pytest.raises(ValidationError):
        provider.generate_structured(LLMRequest(prompt="{}"), Answer)


def test_tool_proposal_or_text(provider: LLMProvider) -> None:
    tool = ToolDefinition(name="lookup", description="Find a term", input_schema={"type": "object"})
    request = LLMRequest(prompt="cart")
    assert provider.generate_with_tools(request, [tool]).output.tool_calls == [
        ToolCall(name="lookup", arguments={"query": "cart"}, call_id="c1")
    ]
    assert provider.generate_with_tools(request, []).output == AssistantMessage(content="cart")


@pytest.mark.parametrize("prompt", ["", "  ", 42, None])
def test_invalid_prompt(prompt: object) -> None:
    with pytest.raises(ValidationError):
        LLMRequest.model_validate({"prompt": prompt})


@pytest.mark.parametrize("usage", [{}, {"total_tokens": -1}, {"input_tokens": True}])
def test_invalid_usage(usage: dict) -> None:
    with pytest.raises(ValidationError):
        TokenUsage.model_validate(usage)


@pytest.mark.parametrize(
    "output",
    [
        " ",
        [],
        {},
        {"content": " "},
        {"tool_calls": [{"call_id": "c1", "name": "lookup", "arguments": "invalid"}]},
    ],
)
def test_invalid_tool_response(output: object) -> None:
    with pytest.raises(ValidationError):
        LLMResponse[AssistantMessage].model_validate(
            {"output": output, "provider": "fake", "model": "echo"}
        )


def test_tool_cycle(provider: LLMProvider) -> None:
    tools = [
        ToolDefinition(name="lookup", description="Find a term", input_schema={"type": "object"})
    ]
    request = LLMRequest(prompt="cart", system_prompt="Check the catalog")
    assert request.messages == [
        SystemMessage(content="Check the catalog"),
        UserMessage(content="cart"),
    ]
    assert set(request.model_dump()) == {"messages"}
    for call_id, query, result in [("c1", "cart", "item-7"), ("c2", "item-7", "In stock")]:
        reply = provider.generate_with_tools(request, tools).output
        assert reply.tool_calls == [
            ToolCall(name="lookup", arguments={"query": query}, call_id=call_id)
        ]
        request = LLMRequest(
            messages=[*request.messages, reply, ToolResultMessage(call_id=call_id, content=result)]
        )
    final = provider.generate_with_tools(request, tools).output
    assert final == AssistantMessage(content="In stock")
    assert len(request.messages) == 6


def test_parallel_results_in_reverse_order() -> None:
    calls = [ToolCall(name="lookup", arguments={"query": key}, call_id=key) for key in ("a", "b")]
    request = LLMRequest(
        messages=[
            UserMessage(content="Check both"),
            AssistantMessage(content="Checking", tool_calls=calls),
            ToolResultMessage(call_id="b", content={"stock": 0}),
            ToolResultMessage(call_id="a", content={"stock": 1}),
            AssistantMessage(content="Only a is available"),
            UserMessage(content="What does it cost?"),
        ]
    )
    assert LLMRequest.model_validate_json(request.model_dump_json()) == request


@pytest.mark.parametrize(
    "data",
    [
        {"messages": []},
        {"messages": [{"role": "invalid", "content": "x"}]},
        {"messages": [{"role": "system", "content": " "}]},
        {"messages": [{"role": "user", "content": "x", "tool_calls": []}]},
        {"messages": [{"role": "tool", "content": "x"}]},
        {"messages": [{"role": "user", "content": "x"}], "prompt": "y"},
        {"messages": [{"role": "user", "content": "x"}], "system_prompt": "y"},
    ],
)
def test_invalid_history(data: dict) -> None:
    with pytest.raises(ValidationError):
        LLMRequest.model_validate(data)


@pytest.mark.parametrize("fields", [{}, {"call_id": None}, {"call_id": ""}, {"call_id": "  "}])
def test_call_requires_id(fields: dict) -> None:
    with pytest.raises(ValidationError):
        ToolCall(name="lookup", arguments={}, **fields)


def test_duplicate_parallel_ids() -> None:
    call = ToolCall(name="lookup", arguments={}, call_id="a")
    with pytest.raises(ValidationError, match="Duplicate"):
        AssistantMessage(tool_calls=[call, call])


@pytest.mark.parametrize(
    "sequence",
    [
        ["result"],
        ["call", "unknown"],
        ["call", "result", "result"],
        ["call"],
        ["call", "user", "result"],
        ["call", "result", "call", "result"],
    ],
)
def test_invalid_associations(sequence: list[str]) -> None:
    messages = {
        "call": AssistantMessage(tool_calls=[ToolCall(name="lookup", arguments={}, call_id="a")]),
        "result": ToolResultMessage(call_id="a", content="ok"),
        "unknown": ToolResultMessage(call_id="b", content="ok"),
        "user": UserMessage(content="Continue"),
    }
    with pytest.raises(ValidationError):
        LLMRequest(messages=[messages[key] for key in sequence])


@pytest.mark.parametrize(
    "schema",
    [
        {},
        {"type": "string"},
        {"type": ["object", "bogus"]},
        {"type": ["object", "object"]},
        {"properties": {"x": {"type": "bogus"}}},
        {"properties": {"x": {"items": {"required": "name"}}}},
        {"allOf": [{"oneOf": []}]},
        {"properties": []},
        {"properties": {"x": 1}},
        {"required": "x"},
        {"required": [1]},
        {"required": ["x", "x"]},
    ],
)
def test_invalid_tool_schema(schema: dict) -> None:
    with pytest.raises(ValidationError):
        ToolDefinition(name="lookup", description="Find", input_schema=schema)


def test_schema_allows_extensions() -> None:
    schema = {
        "type": ["object", "null"],
        "properties": {"x": {"type": "string"}},
        "required": ["x"],
        "x-custom": True,
    }
    assert (
        ToolDefinition(name="lookup", description="Find", input_schema=schema).input_schema
        == schema
    )


@pytest.mark.parametrize("keyword", ["anyOf", "allOf", "oneOf"])
def test_composed_object_schema(keyword: str) -> None:
    schema = {
        keyword: [{"type": "object", "required": ["x"]}, {"type": "object", "required": ["y"]}]
    }
    tool = ToolDefinition(name="lookup", description="Find", input_schema=schema)
    assert tool.input_schema == schema


@pytest.fixture
def completed_request() -> LLMRequest:
    calls = [ToolCall(name="lookup", arguments={}, call_id=key) for key in ("a", "b")]
    return LLMRequest(
        messages=[
            UserMessage(content="Check both"),
            AssistantMessage(tool_calls=calls),
            ToolResultMessage(call_id="a", content="ok"),
            ToolResultMessage(call_id="b", content="ok"),
        ]
    )


def test_revalidation_detects_removed_result(completed_request: LLMRequest) -> None:
    completed_request.messages.pop()
    with pytest.raises(ValidationError, match="Missing tool results"):
        revalidate_request(completed_request)


@pytest.mark.parametrize(("new_id", "error"), [("", "call_id"), ("a", "Duplicate")])
def test_revalidation_checks_nested_ids(
    completed_request: LLMRequest, new_id: str, error: str
) -> None:
    reply = completed_request.messages[1]
    assert isinstance(reply, AssistantMessage)
    reply.tool_calls[1].call_id = new_id
    with pytest.raises(ValidationError, match=error):
        revalidate_request(completed_request)


def test_revalidation_checks_current_tool_schema(completed_request: LLMRequest) -> None:
    tool = ToolDefinition(
        name="lookup",
        description="Find",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
    )
    request, tools = revalidate_request(completed_request, [tool])
    assert request == completed_request
    assert tools == [tool]
    tool.input_schema["properties"]["query"]["type"] = "bogus"
    assert tools[0].input_schema["properties"]["query"]["type"] == "string"
    with pytest.raises(ValidationError, match="Invalid Draft 2020-12"):
        revalidate_request(completed_request, [tool])

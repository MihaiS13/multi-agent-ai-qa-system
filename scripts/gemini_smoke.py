"""Explicitly opt-in live Gemini check. Generation may incur charges."""

import argparse
import logging
import re
from contextlib import closing
from math import ceil
from time import perf_counter

from jsonschema import Draft202012Validator
from pydantic import BaseModel

from ai_qa.config import Settings
from ai_qa.llm import AssistantMessage, LLMRequest, ToolDefinition, ToolResultMessage
from ai_qa.llm.errors import (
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
from ai_qa.llm.gemini import GeminiProvider


class Answer(BaseModel):
    answer: int


_STATUS_TOOL = ToolDefinition(
    name="get_test_environment_status",
    description="Return the synthetic status code for a test environment.",
    input_schema={
        "type": "object",
        "properties": {"environment": {"type": "string", "enum": ["staging"]}},
        "required": ["environment"],
        "additionalProperties": False,
    },
)


def _environment_status(environment: str) -> str:
    """Return fixture data without inspecting a real environment."""
    return {"staging": "READY_742"}[environment]


def _tool_result(reply: AssistantMessage) -> ToolResultMessage:
    """Authorize a single known proposal before invoking the local fixture."""
    if len(reply.tool_calls) != 1:
        raise ResponseError("Expected one tool call")
    call = reply.tool_calls[0]
    if call.name != _STATUS_TOOL.name or not call.call_id.strip():
        raise ResponseError("Invalid tool name or call ID")
    if not Draft202012Validator(_STATUS_TOOL.input_schema).is_valid(call.arguments):
        raise ResponseError("Invalid tool arguments")
    status = _environment_status(call.arguments["environment"])
    return ToolResultMessage(call_id=call.call_id, content={"status": status})


_DETAILS = {
    AuthenticationError: "Check credentials.",
    AccessDeniedError: "Access denied.",
    ConfigurationError: "Check provider configuration.",
    RateLimitError: "Rate or quota limit reached.",
    UnsupportedRequestError: "Check model and request compatibility.",
    ResponseError: "Missing, incomplete or invalid output.",
    TransientError: "Connection or service failure.",
    ProviderError: "Provider request failed.",
}


def _failure(exc: Exception) -> str:
    """Only print allowlisted diagnostic values, never exception text."""
    status = exc.http_status if isinstance(exc, ProviderError) else None
    if type(status) is not int or not 100 <= status <= 599:
        status = "unavailable"
    if isinstance(exc, RequestTimeoutError):
        category = (
            exc.category if isinstance(exc.category, TimeoutCategory) else TimeoutCategory.UNKNOWN
        )
        detail = f"RequestTimeoutError category={category}"
    elif type(exc) in _DETAILS:
        detail = f"{type(exc).__name__} {_DETAILS[type(exc)]}"
    else:
        detail = "UnexpectedError Check settings or SDK configuration."
    return f"{detail} http_status={status}"


def _run(provider: GeminiProvider, operation: str) -> None:
    print(f"Starting operation={operation}", flush=True)
    start = perf_counter()
    previous_attempts = 0
    try:
        if operation == "metadata":
            available = provider.model_supports_generation()
            print(
                "generateContent="
                + {True: "listed", False: "not_listed", None: "unknown"}[available]
            )
        elif operation == "text":
            provider.generate_text(LLMRequest(prompt="Reply with the word ready."))
        elif operation == "tools":
            request = LLMRequest(
                prompt="Call get_test_environment_status exactly once with environment "
                "'staging'. After receiving the result, reply with only the exact value "
                "of its status field, without formatting or further calls."
            )
            proposal = provider.generate_with_tools(request, [_STATUS_TOOL]).output
            result = _tool_result(proposal)
            follow_up = LLMRequest(messages=[*request.messages, proposal, result])
            previous_attempts = provider.last_attempts
            print("Continuing operation=tools request=2", flush=True)
            final = provider.generate_with_tools(follow_up, [_STATUS_TOOL]).output
            if final.tool_calls or (final.content or "").strip() != result.content["status"]:
                raise ResponseError("Expected only the returned status")
        else:
            reply = provider.generate_structured(LLMRequest(prompt="What is 2 + 2?"), Answer)
            if reply.output.answer != 4:
                raise ResponseError("Unexpected answer")
    except Exception as exc:
        raise SystemExit(f"Failed operation={operation} {_failure(exc)}") from None
    finally:
        print(
            f"operation={operation} elapsed={perf_counter() - start:.3f}s "
            f"attempts={previous_attempts + provider.last_attempts}",
            flush=True,
        )
    print(f"Passed operation={operation}", flush=True)


def main() -> None:
    """Require explicit opt-in before loading any credentials."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--live", action="store_true", required=True, help="Authorize the selected live operation"
    )
    parser.add_argument(
        "--operation",
        choices=("metadata", "text", "structured", "tools", "both"),
        default="both",
        help="Default: text then structured. Metadata never generates content. "
        "Tools checks one local tool with up to two generation requests.",
    )
    args = parser.parse_args()
    operations = ("text", "structured") if args.operation == "both" else (args.operation,)
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        settings = Settings(llm_max_retries=0)
        model = settings.llm_model
        if not re.fullmatch(r"(?:models/)?gemini-[A-Za-z0-9._-]+", model) or (
            settings.llm_api_key and settings.llm_api_key.get_secret_value() in model
        ):
            model = "[redacted]"
        name = "gemini" if settings.llm_provider.casefold() == "gemini" else "[unsupported]"
        print(
            f"provider={name} model={model} "
            f"timeout={ceil(settings.llm_timeout_seconds * 1000) / 1000:g}s "
            f"max_retries={settings.llm_max_retries}",
            flush=True,
        )
        with closing(GeminiProvider(settings)) as provider:
            for operation in operations:
                _run(provider, operation)
    except Exception as exc:
        raise SystemExit(f"Setup or cleanup failed: {_failure(exc)}") from None
    finally:
        logging.disable(previous)


if __name__ == "__main__":
    main()

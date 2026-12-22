"""Offline diagnostics with synthetic settings and a mocked SDK boundary."""

import sys
from unittest.mock import Mock, call, patch

import httpx2
import pytest
from google.genai import errors, types
from pydantic import SecretStr
from scripts import gemini_smoke as smoke

from ai_qa.config import Settings
from ai_qa.llm import LLMRequest
from ai_qa.llm.errors import ProviderError, RequestTimeoutError, TransientError
from ai_qa.llm.gemini import GeminiProvider


@pytest.fixture
def settings() -> Settings:
    return Settings.model_construct(
        llm_provider="gemini",
        llm_model="gemini-offline",
        llm_api_key=SecretStr("private-marker"),
        llm_timeout_seconds=1.25,
        llm_max_retries=0,
    )


@pytest.mark.parametrize(
    ("cause", "category", "status"),
    [
        (httpx2.ConnectTimeout("private-marker"), "connect_timeout", None),
        (httpx2.ReadTimeout("private-marker"), "read_timeout", None),
        (httpx2.WriteTimeout("private-marker"), "write_timeout", None),
        (httpx2.PoolTimeout("private-marker"), "pool_timeout", None),
        (TimeoutError("private-marker"), "unknown_timeout", None),
        (errors.APIError(408, {}), "server_timeout", 408),
        (errors.APIError(504, {}), "server_timeout", 504),
    ],
)
def test_timeout_details_and_retries(
    settings: Settings, cause: Exception, category: str, status: int | None
) -> None:
    sdk = Mock()
    sdk.models.generate_content.side_effect = cause
    provider = GeminiProvider(settings.model_copy(update={"llm_max_retries": 2}), client=sdk)
    with patch("ai_qa.llm.gemini.sleep") as delay, pytest.raises(RequestTimeoutError) as caught:
        provider.generate_text(LLMRequest(prompt="private-marker"))
    error = caught.value
    assert isinstance(error, TransientError)
    assert error.category == category and error.http_status == status
    assert error.__context__ is None and "private-marker" not in str(error)
    assert sdk.models.generate_content.call_count == provider.last_attempts == 3
    assert delay.call_args_list == [call(0.5), call(1.0)]


def test_existing_exception_compatibility() -> None:
    error = RequestTimeoutError("old message")
    assert str(error) == "old message"
    assert isinstance(error, ProviderError)
    assert error.category == "unknown_timeout" and error.http_status is None


@pytest.mark.parametrize(
    "args", [[], ["--operation", "metadata"], ["--operation", "tools"], ["--liv"]]
)
def test_opt_in_required(args: list[str]) -> None:
    with (
        patch.object(sys, "argv", ["smoke", *args]),
        patch.object(smoke, "Settings") as load,
        pytest.raises(SystemExit) as caught,
    ):
        smoke.main()
    assert caught.value.code == 2
    load.assert_not_called()


def run_smoke(settings: Settings, sdk: Mock, *args: str) -> None:
    with (
        patch.object(sys, "argv", ["smoke", "--live", *args]),
        patch.object(smoke, "Settings", return_value=settings) as load,
        patch("ai_qa.llm.gemini.genai.Client", return_value=sdk),
    ):
        smoke.main()
        load.assert_called_once_with(llm_max_retries=0)
    sdk.close.assert_called_once()


@pytest.mark.parametrize(
    ("actions", "expected"),
    [(["generateContent"], "listed"), ([], "not_listed"), (None, "unknown")],
)
def test_metadata_only(
    settings: Settings, capsys: pytest.CaptureFixture[str], actions: list[str] | None, expected: str
) -> None:
    sdk = Mock()
    sdk.models.get.return_value = types.Model(
        name="models/gemini-offline", supported_actions=actions, description="private-marker"
    )
    run_smoke(settings, sdk, "--operation", "metadata")
    sdk.models.generate_content.assert_not_called()
    sdk.models.get.assert_called_once()
    assert sdk.models.get.call_args.kwargs["model"] == settings.llm_model
    assert sdk.models.get.call_args.kwargs["config"].http_options.retry_options.attempts == 1
    output = capsys.readouterr().out
    assert f"generateContent={expected}" in output and "private-marker" not in output
    assert "attempts=1" in output


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--operation", "text"], ["text"]),
        (["--operation", "structured"], ["structured"]),
        ([], ["text", "structured"]),
    ],
)
def test_selected_generations(
    settings: Settings, capsys: pytest.CaptureFixture[str], args: list[str], expected: list[str]
) -> None:
    sdk = Mock()
    operations = []

    def respond(**kwargs):
        operation = "structured" if kwargs["config"].response_json_schema else "text"
        operations.append(operation)
        text = '{"answer":4}' if operation == "structured" else "private-marker"
        return types.GenerateContentResponse(
            candidates=[
                types.Candidate(
                    finish_reason="STOP", content=types.Content(parts=[types.Part(text=text)])
                )
            ]
        )

    sdk.models.generate_content.side_effect = respond
    with patch("builtins.print", wraps=print) as printer:
        run_smoke(settings, sdk, *args)
    assert operations == expected
    sdk.models.get.assert_not_called()
    output = capsys.readouterr().out
    assert "provider=gemini model=gemini-offline timeout=1.25s max_retries=0" in output
    assert output.count("attempts=1") == len(expected)
    assert "elapsed=" in output and "private-marker" not in output
    for op in expected:
        printer.assert_any_call(f"Starting operation={op}", flush=True)


@pytest.mark.parametrize(
    ("cause", "expected"),
    [
        (
            errors.APIError(403, {"error": {"message": "private-marker"}}),
            "AccessDeniedError Access denied. http_status=403",
        ),
        (errors.APIError(504, {}), "category=server_timeout http_status=504"),
        (
            httpx2.HTTPStatusError(
                "private-marker",
                request=httpx2.Request("GET", "https://private-marker"),
                response=httpx2.Response(502),
            ),
            "ProviderError Provider request failed. http_status=502",
        ),
        (httpx2.ReadTimeout("private-marker"), "category=read_timeout http_status=unavailable"),
        (RuntimeError("https://private-marker"), "UnexpectedError"),
        (None, "ResponseError"),
    ],
)
def test_failure_redaction(
    settings: Settings, capsys: pytest.CaptureFixture[str], cause: Exception | None, expected: str
) -> None:
    sdk = Mock()
    sdk.models.get.side_effect = cause
    sdk.models.get.return_value = None
    settings = settings.model_copy(
        update={"llm_model": "https://private-marker?key=private-marker"}
    )
    with pytest.raises(SystemExit) as error:
        run_smoke(settings, sdk, "--operation", "metadata")
    output = capsys.readouterr()
    report = output.out + output.err + str(error.value)
    assert expected in report and "attempts=1" in report
    assert "private-marker" not in report and "https://" not in report
    sdk.models.get.assert_called_once()
    sdk.models.generate_content.assert_not_called()


def test_no_credentials(settings: Settings) -> None:
    with pytest.raises(SystemExit, match="AuthenticationError"):
        run_smoke(
            settings.model_copy(update={"llm_api_key": None}), Mock(), "--operation", "metadata"
        )


def test_structured_mismatch_does_not_print_reply(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    sdk = Mock()
    sdk.models.generate_content.return_value = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                finish_reason="STOP",
                content=types.Content(parts=[types.Part(text='{"answer":123456}')]),
            )
        ]
    )
    with pytest.raises(SystemExit, match="operation=structured ResponseError") as error:
        run_smoke(settings, sdk, "--operation", "structured")
    output = capsys.readouterr()
    assert "123456" not in output.out + output.err + str(error.value)
    sdk.models.generate_content.assert_called_once()


def _turn(*parts: types.Part) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                finish_reason="STOP", content=types.Content(role="model", parts=list(parts))
            )
        ]
    )


def _proposal(
    call_id: str | None = "call-1", name: str = "get_test_environment_status", **args: object
) -> types.Part:
    return types.Part(
        function_call=types.FunctionCall(name=name, id=call_id, args=args),
        thought_signature=b"private-signature",
    )


@pytest.mark.parametrize("call_id", ["call-1", None])
def test_tools_round_trip(
    settings: Settings, capsys: pytest.CaptureFixture[str], call_id: str | None
) -> None:
    sdk = Mock()
    proposal = _turn(types.Part(text="private-marker"), _proposal(call_id, environment="staging"))
    generate = sdk.models.generate_content
    generate.side_effect = [proposal, _turn(types.Part(text=" READY_742\n"))]
    with patch.object(smoke, "_environment_status", wraps=smoke._environment_status) as local:
        run_smoke(settings, sdk, "--operation", "tools")
    local.assert_called_once_with("staging")
    assert generate.call_count == 2
    first, second = generate.call_args_list
    for attempt in (first, second):
        config = attempt.kwargs["config"]
        assert config.automatic_function_calling.disable
        assert config.automatic_continuation is False
        assert config.http_options.retry_options.attempts == 1
        assert config.http_options.timeout == 1250
        (declaration,) = config.tools[0].function_declarations
        assert declaration.name == "get_test_environment_status"
        assert declaration.parameters_json_schema == smoke._STATUS_TOOL.input_schema
    user, assistant, result = second.kwargs["contents"]
    assert first.kwargs["contents"] == [user]
    assert "READY_742" not in user.parts[0].text
    assert assistant == proposal.candidates[0].content
    assert assistant.parts[1].thought_signature == b"private-signature"
    response = result.parts[0].function_response
    assert response.name == "get_test_environment_status"
    assert response.id == call_id
    assert response.response == {"status": "READY_742"}
    report = capsys.readouterr().out
    assert "Passed operation=tools" in report and "attempts=2" in report
    assert "private-marker" not in report and "READY_742" not in report


@pytest.mark.parametrize(
    "proposal",
    [
        _turn(types.Part(text="No call")),
        _turn(_proposal(name="unexpected", environment="staging")),
        _turn(_proposal()),
        _turn(_proposal(environment="production")),
        _turn(_proposal(environment=42)),
        _turn(_proposal(environment="staging", extra=True)),
        _turn(_proposal(" ", environment="staging")),
        _turn(_proposal(environment="staging"), _proposal("call-2", environment="staging")),
    ],
)
def test_tools_reject_invalid_proposals(
    settings: Settings, proposal: types.GenerateContentResponse
) -> None:
    sdk = Mock()
    sdk.models.generate_content.return_value = proposal
    with (
        patch.object(smoke, "_environment_status") as local,
        pytest.raises(SystemExit, match="operation=tools ResponseError"),
    ):
        run_smoke(settings, sdk, "--operation", "tools")
    local.assert_not_called()
    sdk.models.generate_content.assert_called_once()


@pytest.mark.parametrize(
    "final",
    [
        _turn(_proposal(environment="staging")),
        _turn(types.Part(text="READY_742"), _proposal("call-2", environment="staging")),
        _turn(types.Part(text="Not READY_742")),
        httpx2.ReadTimeout("private-marker"),
    ],
)
def test_tools_never_issue_third_request(
    settings: Settings, final: object, capsys: pytest.CaptureFixture[str]
) -> None:
    sdk = Mock()
    sdk.models.generate_content.side_effect = [_turn(_proposal(environment="staging")), final]
    with (
        patch.object(smoke, "_environment_status", wraps=smoke._environment_status) as local,
        pytest.raises(SystemExit, match="operation=tools") as error,
    ):
        run_smoke(settings, sdk, "--operation", "tools")
    local.assert_called_once_with("staging")
    assert sdk.models.generate_content.call_count == 2
    output = capsys.readouterr().out
    assert "attempts=2" in output and "Passed" not in output
    assert "private-marker" not in output + str(error.value)
    if isinstance(final, httpx2.ReadTimeout):
        assert "read_timeout" in str(error.value)

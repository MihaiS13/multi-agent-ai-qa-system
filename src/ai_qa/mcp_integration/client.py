"""Short-lived, single-owner SauceDemo exploration over local MCP stdio."""

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from time import monotonic

from jsonschema import Draft202012Validator
from mcp import ClientSession, types
from pydantic import BaseModel, ConfigDict, Field

from .registry import PERMITTED, ExplorationError, authorize, discover, sanitized
from .scope import Observation, catalog, snapshot
from .server import server


class Limits(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        strict=True,
        extra="forbid",
        hide_input_in_errors=True,
        revalidate_instances="always",
    )
    startup_seconds: float = Field(default=30, gt=0, le=90)
    action_seconds: float = Field(default=20, gt=0, le=60)
    total_seconds: float = Field(default=90, gt=0, le=300)
    actions: int = Field(default=10, ge=1, le=120)
    result_bytes: int = Field(default=65536, ge=1, le=262144)


class Browser:
    """One authorized AG-004 session. The caller must own the async context."""

    tools = PERMITTED

    def __init__(
        self,
        session: ClientSession,
        registry: dict[str, Draft202012Validator],
        limits: Limits,
        deadline: float,
    ) -> None:
        self._session = session
        self._registry = registry
        self._limits = limits
        self._deadline = deadline
        self._remaining = limits.actions
        self._owner = asyncio.current_task()
        self._active = True
        self._url = "about:blank"
        self._products = catalog()
        self._after_logout = False
        self._targets = {}

    async def _invoke(self, name: str, arguments: dict) -> str:
        if not self._registry[name].is_valid(arguments):
            raise ExplorationError("schema_rejected")
        result = await self._session.call_tool(name, arguments)
        if not isinstance(result, types.CallToolResult):
            raise ExplorationError("invalid_result")
        if result.is_error:
            raise ExplorationError("tool_error")
        if len(result.model_dump_json().encode()) > self._limits.result_bytes:
            raise ExplorationError("result_limit")
        if (
            result.structured_content is not None
            or not result.content
            or any(not isinstance(item, types.TextContent) for item in result.content)
        ):
            raise ExplorationError("invalid_result")
        return "\n".join(item.text for item in result.content)

    async def _check_tab(self, expected: tuple[str, ...] = ()) -> None:
        text = await self._invoke("browser_tabs", {"action": "list"})
        expected = expected or (self._url,)
        rows = [line for line in text.splitlines() if re.match(r"^- \d+:", line)]
        for url in expected:
            if len(rows) == 1 and re.fullmatch(
                r"- 0: \(current\) \[[^\[\]]*\]\(" + re.escape(url) + r"\)", rows[0]
            ):
                self._url = url
                return
        raise ExplorationError("scope_violation")

    async def call(self, name: str, arguments: dict[str, str]) -> Observation:
        if not self._active or asyncio.current_task() is not self._owner:
            raise ExplorationError("inactive_session")
        args, dest = authorize(
            name, arguments, self._url, self._targets, self._products, self._after_logout
        )
        if self._url == "about:blank" and name != "browser_navigate":
            raise ExplorationError("navigation_required")
        if self._remaining <= 0:
            raise ExplorationError("action_limit")
        remaining = self._deadline - monotonic()
        if remaining <= 0:
            raise ExplorationError("timeout")
        if name != "browser_snapshot":
            self._after_logout = (
                name == "browser_click" and self._targets[args["target"]] == "Logout"
            )
        self._remaining -= 1
        self._targets = {}
        # A cancelled or failed action leaves browser state unknown. Fail closed.
        self._active = False
        return await sanitized("protocol_error", self._action(name, args, remaining, dest))

    async def _action(self, name: str, args: dict, remaining: float, dest: str) -> Observation:
        async with asyncio.timeout(min(remaining, self._limits.action_seconds)):
            await self._check_tab()
            text = await self._invoke(name, args)
            await self._check_tab((dest,) if name == "browser_navigate" else (dest, self._url))
            if "### Open tabs" in text or any(
                line != "- Page URL: " + self._url
                for line in text.splitlines()
                if line.startswith("- Page URL:")
            ):
                raise ExplorationError("scope_violation")
            observation = (
                snapshot(text, self._url, self._products)
                if name == "browser_snapshot"
                else Observation(name, self._url)
            )
            self._targets = {ref: key for key, ref in observation.targets}
            self._active = True
            return observation


async def _start(stack: AsyncExitStack, limits: Limits | None) -> Browser:
    try:
        settings = Limits() if limits is None else Limits.model_validate(limits)
    except ValueError:
        settings = None
    if settings is None:
        raise ExplorationError("invalid_limits")
    deadline = monotonic() + settings.total_seconds
    async with asyncio.timeout(min(settings.startup_seconds, settings.total_seconds)):
        session, ready = await stack.enter_async_context(server())
        init = await session.initialize()
        if (
            init.protocol_version != "2025-11-25"
            or init.capabilities.tools is None
            or init.server_info.name != "Playwright"
            or init.server_info.version != "1.67.0-alpha-2026-12-17"
        ):
            raise ExplorationError("incompatible_server")
        registry = await discover(session)
        browser = Browser(session, registry, settings, deadline)
        await browser._check_tab()
        if not ready.is_file():
            raise ExplorationError("scope_unavailable")
        return browser


@asynccontextmanager
async def explore(
    agent_id: str, *, authorized: bool = False, limits: Limits | None = None
) -> AsyncIterator[Browser]:
    """Trusted workflow code supplies identity and independent exploration approval."""
    if type(agent_id) is not str or agent_id != "AG-004" or authorized is not True:
        raise ExplorationError("unauthorized")
    stack = AsyncExitStack()
    try:
        browser = await sanitized("connection_failed", _start(stack, limits))
        try:
            yield browser
        finally:
            browser._active = False
    finally:
        await sanitized("cleanup_failed", stack.aclose())

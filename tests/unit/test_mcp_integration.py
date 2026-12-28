"""Synthetic MCP sessions and a real local stdio peer. No browser or network."""

import asyncio
import logging
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from mcp import StdioServerParameters, types
from pydantic import ValidationError
from scripts import mcp_smoke

from ai_qa.mcp_integration import HOME, ExplorationError, Limits, client, explore, scope, server
from ai_qa.mcp_integration.registry import PERMITTED, authorize, discover

VERSION = "1.67.0-alpha-2026-12-17"
SCHEMA = {"type": "object"}
SNAPSHOT = """### Snapshot r1
- textbox "Username" [ref=e1]
- textbox "Password" [ref=e2]
- button "Login" [ref=e3]
- text: secret-marker
"""


def tool(name, schema=None):
    return types.Tool(name=name, description="test", input_schema=schema or SCHEMA)


def reply(text, error=False):
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=error)


class Peer:
    def __init__(self):
        self.info = SimpleNamespace(
            protocol_version="2025-11-25",
            capabilities=SimpleNamespace(tools=True),
            server_info=SimpleNamespace(name="Playwright", version=VERSION),
        )
        self.initialize = AsyncMock(return_value=self.info)
        self.tools = [tool(n) for n in (*PERMITTED, "browser_tabs", "browser_evaluate")]
        self.list_tools = AsyncMock(return_value=types.ListToolsResult(tools=self.tools))
        self.url = "about:blank"
        self.extra = ""
        self.clicked = False
        self.closed = False
        self.ready = True
        self.call_tool = AsyncMock(side_effect=self.answer)

    async def answer(self, name, args):
        if name == "browser_tabs":
            assert args == {"action": "list"}
            return reply(f"### Result\n- 0: (current) [Title]({self.url})\n" + self.extra)
        if name == "browser_navigate":
            self.url = HOME
        if name == "browser_snapshot":
            return reply(SNAPSHOT + ("Username is required" if self.clicked else ""))
        if name == "browser_click":
            self.clicked = True
        return reply("### Page\n- Page URL: " + self.url)

    @asynccontextmanager
    async def open(self):
        try:
            yield self, SimpleNamespace(is_file=lambda: self.ready)
        finally:
            self.closed = True


@pytest.fixture
def peer(monkeypatch):
    fake = Peer()
    monkeypatch.setattr(client, "server", fake.open)
    return fake


def approved(**settings):
    return explore("AG-004", authorized=True, limits=Limits(**settings))


async def navigate(browser):
    return await browser.call("browser_navigate", {"url": HOME})


def test_entire_flow_and_expired_reference(peer):
    async def run():
        async with approved() as browser:
            assert browser.tools == PERMITTED
            with pytest.raises(ExplorationError, match="navigation_required"):
                await browser.call("browser_snapshot", {})
            await navigate(browser)
            observed = await browser.call("browser_snapshot", {})
            assert observed.trust == "untrusted" and observed.login_ref == "e3"
            assert "secret-marker" not in repr(observed)
            await browser.call("browser_click", {"target": "e3"})
            with pytest.raises(ExplorationError, match="invalid_arguments"):
                await browser.call("browser_click", {"target": "e3"})
        assert peer.closed
        with pytest.raises(ExplorationError, match="inactive_session"):
            await navigate(browser)

    asyncio.run(run())


def test_opt_in(peer, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["mcp_smoke"])
    with pytest.raises(SystemExit):
        mcp_smoke.main()
    peer.initialize.assert_not_called()
    monkeypatch.setattr(sys, "argv", ["mcp_smoke", "--live"])
    assert mcp_smoke.main() == 0 and peer.clicked and peer.closed
    assert "secret-marker" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("agent", "grant"), [("AG-007", True), ("AG-004", False), ("AG-004", 1), (None, True)]
)
def test_deny_before_launch(peer, agent, grant):
    async def run():
        async with explore(agent, authorized=grant):
            pytest.fail()

    with pytest.raises(ExplorationError, match="unauthorized"):
        asyncio.run(run())
    peer.initialize.assert_not_called()


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("browser_navigate", {"url": u})
        for u in (
            "https://www.saucedemo.com.evil.invalid/",
            "http://www.saucedemo.com/",
            HOME + "inventory.html",
            HOME + "?redirect=evil",
            "file:///tmp/x",
            "javascript:alert(1)",
            "https://www.saucedemo.com@other.invalid/",
            "data:text/plain,x",
        )
    ]
    + [
        ("browser_run_code_unsafe", {}),
        ("browser_evaluate", {}),
        ("browser_file_upload", {}),
        ("browser_tabs", {"action": "list"}),
        ("browser_tabs", {"action": "new"}),
        ("browser_type", {}),
        ("unknown", {}),
        ("browser_snapshot", {"filename": "../x"}),
        ("browser_snapshot", {"target": "css=html"}),
        ("browser_click", {"target": "css=button"}),
        ("browser_click", {"target": "e2"}),
        ("browser_click", {"target": "e3", "button": "middle"}),
        ("browser_click", {"target": None}),
        ("browser_click", None),
    ],
)
def test_policy_before_dispatch(peer, name, args):
    async def run():
        async with approved() as browser:
            await navigate(browser)
            await browser.call("browser_snapshot", {})
            peer.call_tool.reset_mock()
            with pytest.raises(ExplorationError):
                await browser.call(name, args)
            peer.call_tool.assert_not_called()

    asyncio.run(run())


def test_pagination(peer):
    first = types.ListToolsResult(tools=peer.tools[:2], next_cursor="second")
    peer.list_tools.side_effect = [first, types.ListToolsResult(tools=peer.tools[2:])]
    registry = asyncio.run(discover(peer))
    assert set(registry) == set(PERMITTED) | {"browser_tabs"}
    assert peer.list_tools.call_args.kwargs["params"].cursor == "second"


@pytest.mark.parametrize(
    "bad", ["duplicate", "missing", "metadata", "schema", "reference", "cursor", "large"]
)
def test_discovery_rejections(peer, bad):
    page = peer.list_tools.return_value
    if bad == "duplicate":
        page.tools.append(tool("browser_tabs"))
    elif bad == "missing":
        page.tools.pop(0)
    elif bad == "metadata":
        page.tools.append(tool("bad tool"))
    elif bad == "schema":
        page.tools.append(
            tool("invalid", {"type": "object", "properties": {"a": {"type": "bogus"}}})
        )
    elif bad == "reference":
        page.tools.append(tool("invalid", {"type": "object", "$ref": "https://example.invalid/"}))
    elif bad == "cursor":
        page.tools = []
        page.next_cursor = "loop"
    else:
        page.tools.append(tool("large", {"type": "object", "description": "x" * 140000}))
    with pytest.raises(ExplorationError):
        asyncio.run(discover(peer))


def test_discovered_schema_enforced(peer):
    peer.list_tools.return_value.tools[0] = tool(
        "browser_navigate", {"type": "object", "required": ["missing"]}
    )

    async def run():
        async with approved() as browser:
            await navigate(browser)

    with pytest.raises(ExplorationError, match="schema_rejected"):
        asyncio.run(run())
    assert all(c.args[0] == "browser_tabs" for c in peer.call_tool.call_args_list)


@pytest.mark.parametrize(
    "bad", ["protocol", "capability", "version", "guard", "init", "startup_timeout"]
)
def test_startup_failures(peer, bad):
    if bad == "protocol":
        peer.info.protocol_version = "invalid"
    elif bad == "capability":
        peer.info.capabilities.tools = None
    elif bad == "version":
        peer.info.server_info.version = "drift"
    elif bad == "guard":
        peer.ready = False
    elif bad == "init":
        peer.initialize.side_effect = RuntimeError("secret-marker")
    else:

        async def stall():
            await asyncio.sleep(10)

        peer.initialize.side_effect = stall

    async def run():
        async with approved(startup_seconds=0.05):
            pytest.fail()

    with pytest.raises(ExplorationError) as caught:
        asyncio.run(run())
    assert peer.closed and "secret-marker" not in repr(caught.value)
    if bad == "startup_timeout":
        assert str(caught.value) == "timeout"


@pytest.mark.parametrize(
    ("fault", "category"),
    [
        ("redirect", "scope_violation"),
        ("popup", "scope_violation"),
        ("reported_url", "scope_violation"),
        ("oversize", "result_limit"),
        ("structured", "invalid_result"),
        ("server", "tool_error"),
        ("broken", "protocol_error"),
        ("stall", "timeout"),
        ("empty", "invalid_result"),
    ],
)
def test_action_failures_poison_session(peer, fault, category):
    async def answer(name, args):
        result = await peer.answer(name, args)
        if name == "browser_navigate":
            if fault == "redirect":
                peer.url = "https://secret-marker.invalid"
            if fault == "popup":
                peer.extra = "- 1: [secret-marker](about:blank)"
            if fault == "reported_url":
                return reply("- Page URL: https://secret-marker.invalid")
            if fault == "oversize":
                return reply("secret-marker" * 1000)
            if fault == "structured":
                result.structured_content = {"secret-marker": True}
            if fault == "server":
                return reply("secret-marker", True)
            if fault == "broken":
                raise RuntimeError("secret-marker")
            if fault == "stall":
                await asyncio.sleep(10)
            if fault == "empty":
                return types.CallToolResult(content=[])
        return result

    peer.call_tool.side_effect = answer

    async def run():
        async with approved(action_seconds=0.05, result_bytes=1024) as browser:
            with pytest.raises(ExplorationError, match=category) as caught:
                await navigate(browser)
            assert caught.value.__context__ is None
            with pytest.raises(ExplorationError, match="inactive_session"):
                await navigate(browser)

    asyncio.run(run())
    assert peer.closed


def test_cancellation(peer):
    async def run():
        async with approved() as browser:
            peer.call_tool.side_effect = asyncio.CancelledError
            await navigate(browser)

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(run())
    assert peer.closed


def test_budget(peer):
    with pytest.raises(ValidationError):
        Limits(actions=True)

    async def run():
        async with approved(actions=1) as browser:
            await navigate(browser)
            with pytest.raises(ExplorationError, match="action_limit"):
                await navigate(browser)

    asyncio.run(run())


def test_pinned_server_parameters(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "secret-marker")
    cli = tmp_path / "node_modules/@playwright/mcp/cli.js"
    cli.parent.mkdir(parents=True)
    cli.touch()
    binary = (
        tmp_path
        / ".cache/mcp-browsers/chromium_headless_shell-1259/test"
        / ("chrome-headless-shell.exe" if sys.platform == "win32" else "chrome-headless-shell")
    )
    binary.parent.mkdir(parents=True)
    binary.touch()
    with patch.object(server.shutil, "which", return_value=str(tmp_path / "node")):
        params = server._parameters(tmp_path)
    assert "--isolated" in params.args and "--sandbox" in params.args
    assert "--allow-unrestricted-file-access" not in params.args
    assert params.args[params.args.index("--allowed-origins") + 1] == HOME.rstrip("/")
    assert "secret-marker" not in repr(params.env)


def test_sdk_log_sanitization(caplog):
    log = logging.getLogger("mcp.client.stdio")
    with server._safe_sdk_logs():
        try:
            raise RuntimeError("secret-marker")
        except RuntimeError:
            log.exception("bad server response %s", "secret-marker")
    log.warning("outside session")
    assert "secret-marker" not in caplog.text
    assert "details withheld" in caplog.text and "outside session" in caplog.text


@pytest.mark.parametrize("cancel", [True, False])
def test_real_sdk_stdio_lifecycle(tmp_path, monkeypatch, cancel):
    """Run a local JSON-RPC peer with the SDK's real pipes and cleanup."""
    stopped = tmp_path / "stopped"
    script = tmp_path / "peer.py"
    script.write_text(
        """
import json, os, sys
from pathlib import Path
assert "GEMINI_API_KEY" not in os.environ and "NODE_OPTIONS" not in os.environ
Path("scope-ready").touch()
for line in sys.stdin:
    msg = json.loads(line)
    if "id" not in msg:
        continue
    if msg["method"] == "initialize":
        result = dict(protocolVersion="2025-11-25", capabilities={"tools": {}},
                      serverInfo=dict(name="Playwright", version="1.67.0-alpha-2026-12-17"))
    elif msg["method"] == "tools/list":
        result = {"tools": [dict(name="browser_"+t,description=t,inputSchema={"type":"object"})
                            for t in ("navigate","navigate_back","click",
                                      "snapshot","tabs","type","select_option")]}
    else:
        result = {"content": [{"type":"text","text":"- 0: (current) [](about:blank)"}]}
    print(json.dumps(dict(jsonrpc="2.0", id=msg["id"], result=result)),flush=True)
Path(sys.argv[1]).touch()
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "secret-marker")
    monkeypatch.setenv("NODE_OPTIONS", "secret-marker")

    def params(work):
        return StdioServerParameters(
            command=sys.executable, cwd=work, args=["-I", "-S", "-u", str(script), str(stopped)]
        )

    monkeypatch.setattr(server, "_parameters", params)

    async def run():
        async with approved(startup_seconds=5) as browser:
            assert browser.tools == PERMITTED
            assert not stopped.exists()
            if cancel:
                asyncio.current_task().cancel()
                await asyncio.sleep(0)

    if cancel:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(run())
    else:
        asyncio.run(run())
    assert stopped.exists()


def test_fixture_login_and_sort(peer, monkeypatch):
    async def answer(name, args):
        if name == "browser_type":
            assert args == {"target": "e2", "text": "private-marker", "submit": True}
            peer.url = scope.INVENTORY
            return reply("private-marker")
        if name == "browser_snapshot" and peer.url == scope.INVENTORY:
            return reply('### Snapshot\n- combobox "Sort products" [ref=e8]\nprivate-marker')
        if name == "browser_select_option":
            assert args == {"target": "e8", "values": [scope.SORT[2]]}
        return await peer.answer(name, args)

    peer.call_tool.side_effect = answer
    original = scope.field_value

    def resolve(label, fixture):
        assert label == "Password" and fixture == "SD-USER-01"
        assert original(label, fixture)
        return "private-marker"

    monkeypatch.setattr(scope, "field_value", resolve)

    async def run():
        async with approved() as browser:
            await navigate(browser)
            state = await browser.call("browser_snapshot", {})
            result = await browser.call(
                "browser_type", {"target": state.ref("Password"), "fixture": "SD-USER-01"}
            )
            assert result.url == scope.INVENTORY
            after = await browser.call("browser_snapshot", {})
            assert "private-marker" not in repr((result, after))
            args = {"target": after.ref("Sort products"), "option": scope.SORT[2]}
            await browser.call("browser_select_option", args)
            with pytest.raises(ExplorationError, match="invalid_arguments"):
                await browser.call("browser_select_option", args)

    asyncio.run(run())


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("browser_type", {"target": "e2", "text": "arbitrary"}),
        ("browser_type", {"target": "e2", "fixture": "SD-USER-03"}),
        ("browser_type", {"target": "e1", "fixture": "synthetic"}),
        ("browser_select_option", {"target": "e2", "option": scope.SORT[0]}),
        ("browser_navigate_back", {}),
        ("browser_navigate", {"url": scope.REVIEW}),
    ],
)
def test_controlled_input_denials(peer, name, args):
    async def run():
        async with approved() as browser:
            await navigate(browser)
            await browser.call("browser_snapshot", {})
            count = peer.call_tool.await_count
            with pytest.raises(ExplorationError, match="invalid_arguments"):
                await browser.call(name, args)
            assert peer.call_tool.await_count == count

    asyncio.run(run())


def test_unexpected_in_scope_transition(peer):
    async def answer(name, args):
        if name == "browser_click":
            peer.url = scope.CART
        return await peer.answer(name, args)

    peer.call_tool.side_effect = answer

    async def run():
        async with approved() as browser:
            await navigate(browser)
            await browser.call("browser_snapshot", {})
            with pytest.raises(ExplorationError, match="scope_violation"):
                await browser.call("browser_click", {"target": "e3"})

    asyncio.run(run())
    assert peer.closed


@pytest.mark.parametrize(
    ("url", "label", "dest"),
    [
        (scope.INVENTORY, "View details for Sauce Labs Backpack", scope.DETAILS[4]),
        (scope.DETAILS[4], "Add to cart", scope.DETAILS[4]),
        (scope.CART, "Remove", scope.CART),
        (scope.CART, "Checkout", scope.INFO),
        (scope.INFO, "Cancel", scope.CART),
        (scope.INFO, "Continue", scope.REVIEW),
        (scope.REVIEW, "Cancel", scope.INVENTORY),
        (scope.REVIEW, "Finish", scope.DONE),
        (scope.DONE, "Back Home", scope.INVENTORY),
        (scope.INVENTORY, "Logout", HOME),
    ],
)
def test_route_policy(url, label, dest):
    products = scope.catalog()
    state = scope.snapshot(
        f'### Snapshot\n- button "{label}" [ref=e4]\n- button "Delete" [ref=e5]', url, products
    )
    assert state.targets == ((label, "e4"),)
    assert authorize("browser_click", {"target": "e4"}, url, {"e4": label}, products)[1] == dest


def test_checkout_input_and_session_policy():
    for field in scope.FIELDS:
        assert scope.field_value(field, "synthetic") == scope.FIELDS[field]
        with pytest.raises(ExplorationError):
            scope.field_value(field, "SD-USER-01")
    assert scope.field_value("Password", "invalid")
    assert authorize("browser_navigate_back", {}, HOME, {}, {}, True) == ({}, HOME)
    with pytest.raises(ExplorationError):
        authorize(
            "browser_select_option",
            {"target": "e1", "option": "other"},
            scope.INVENTORY,
            {"e1": "Sort products"},
            {},
        )

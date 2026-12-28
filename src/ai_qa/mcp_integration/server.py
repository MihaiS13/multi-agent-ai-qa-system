"""Launch the pinned repository-local Microsoft server without npx or a shell."""

import logging
import os
import shutil
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters, stdio_client

ORIGIN = "https://www.saucedemo.com"
HOME = ORIGIN + "/"


@contextmanager
def _safe_sdk_logs() -> Iterator[None]:
    """The SDK can log parsing exceptions containing untrusted server messages."""
    active = ContextVar("mcp_session", default=False)

    def redact(record: logging.LogRecord) -> bool:
        if active.get():
            record.msg = "MCP client diagnostic (details withheld)"
            record.args = ()
            record.exc_info = record.exc_text = record.stack_info = None
        return True

    loggers = [logging.getLogger(name) for name in ("mcp.client.stdio", "client")]
    token = active.set(True)
    for logger in loggers:
        logger.addFilter(redact)
    try:
        yield
    finally:
        for logger in loggers:
            logger.removeFilter(redact)
        active.reset(token)


def _parameters(work: Path) -> StdioServerParameters:
    node = shutil.which("node")
    cli = Path("node_modules/@playwright/mcp/cli.js").resolve(strict=True)
    cache = Path(".cache/mcp-browsers").resolve(strict=True)
    binary = "chrome-headless-shell.exe" if os.name == "nt" else "chrome-headless-shell"
    (shell,) = (cache / "chromium_headless_shell-1259").glob(f"*/{binary}")
    if not node or not shell.is_file():
        raise RuntimeError("missing_runtime")
    # The SDK merges a small platform allowlist. Override profile and output paths.
    env = dict.fromkeys(
        ("TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"), str(work)
    )
    env.update(PATH=str(Path(node).parent), PLAYWRIGHT_BROWSERS_PATH=str(cache))
    return StdioServerParameters(
        command=node,
        cwd=work,
        env=env,
        args=[
            str(cli),
            "--headless",
            "--isolated",
            "--sandbox",
            "--no-webmcp",
            "--block-service-workers",
            "--allowed-origins",
            ORIGIN,
            "--codegen",
            "none",
            "--image-responses",
            "omit",
            "--executable-path",
            str(shell),
            "--output-dir",
            str(work),
            "--timeout-action",
            "5000",
            "--timeout-navigation",
            "15000",
            "--init-page",
            str(Path(__file__).with_name("login_scope.cjs").resolve(strict=True)),
        ],
    )


@asynccontextmanager
async def server() -> AsyncIterator[tuple[ClientSession, Path]]:
    with TemporaryDirectory() as tmp, open(os.devnull, "w") as err, _safe_sdk_logs():
        work = Path(tmp)
        async with (
            stdio_client(_parameters(work), errlog=err) as streams,
            ClientSession(*streams) as session,
        ):
            yield session, work / "scope-ready"

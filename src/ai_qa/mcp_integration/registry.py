"""Discover server contracts, keeping authorization independent of tool metadata."""

import re
from collections.abc import Awaitable

from jsonschema import Draft202012Validator
from mcp import ClientSession, RequestTimeoutError, types

from ai_qa.llm.models import ToolDefinition

from .server import HOME

PERMITTED = (
    "browser_navigate",
    "browser_navigate_back",
    "browser_snapshot",
    "browser_click",
    "browser_type",
    "browser_select_option",
)
_TABS = "browser_tabs"


class ExplorationError(Exception):
    """Fixed diagnostic categories only. No server text, URL or arguments."""


async def sanitized[T](category: str, operation: Awaitable[T]) -> T:
    """Raise after leaving the handler so backend details do not chain."""
    try:
        return await operation
    except ExplorationError:
        raise
    except TimeoutError, RequestTimeoutError:
        category = "timeout"
    except Exception:
        pass
    raise ExplorationError(category)


def _has_reference(value: object) -> bool:
    if isinstance(value, dict):
        return any(
            key in {"$ref", "$dynamicRef", "$recursiveRef"} or _has_reference(v)
            for key, v in value.items()
        )
    return isinstance(value, list) and any(map(_has_reference, value))


async def discover(session: ClientSession) -> dict[str, Draft202012Validator]:
    """Bound pagination, reject ambiguous names and never resolve schema references."""
    return await sanitized("invalid_discovery", _pages(session))


async def _pages(session: ClientSession) -> dict[str, Draft202012Validator]:
    registry = {}
    seen = set()
    cursors = set()
    params = None
    for _ in range(8):
        page = await session.list_tools(params=params)
        if len(page.model_dump_json().encode()) > 131072:
            raise ExplorationError("discovery_limit")
        for tool in page.tools:
            if (
                not re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", tool.name)
                or tool.name in seen
                or len(seen) >= 128
                or len(tool.description or "") > 2048
            ):
                raise ExplorationError("invalid_metadata")
            seen.add(tool.name)
            definition = ToolDefinition(
                name=tool.name, description=tool.description, input_schema=tool.input_schema
            )
            schema = definition.input_schema
            if (
                schema.get("type") != "object"
                or schema.get("$schema", Draft202012Validator.META_SCHEMA["$id"])
                != Draft202012Validator.META_SCHEMA["$id"]
                or _has_reference(schema)
            ):
                raise ExplorationError("invalid_schema")
            if tool.name in (*PERMITTED, _TABS):
                if tool.output_schema is not None:
                    raise ExplorationError("invalid_schema")
                registry[tool.name] = Draft202012Validator(schema)
        cursor = page.next_cursor
        if cursor is None:
            if set(registry) != set((*PERMITTED, _TABS)):
                raise ExplorationError("missing_tools")
            return registry
        if not cursor or len(cursor) > 1024 or cursor in cursors:
            raise ExplorationError("invalid_cursor")
        cursors.add(cursor)
        params = types.PaginatedRequestParams(cursor=cursor)
    raise ExplorationError("discovery_limit")


def authorize(
    name: str,
    arguments: dict[str, str],
    url: str,
    targets: dict[str, str],
    products: dict[str, str],
    after_logout: bool = False,
) -> tuple[dict, str]:
    from .scope import INVENTORY, SORT, buttons, field_value

    if type(name) is not str or name not in PERMITTED:
        raise ExplorationError("tool_denied")
    if (
        type(arguments) is not dict
        or len(arguments) > 2
        or any(type(k) is not str or type(v) is not str for k, v in arguments.items())
    ):
        raise ExplorationError("invalid_arguments")
    if name == "browser_navigate" and arguments == {"url": HOME}:
        return {"url": HOME}, HOME
    if name == "browser_navigate_back" and after_logout and url == HOME and not arguments:
        return {}, HOME
    if name == "browser_snapshot" and not arguments:
        return {}, url
    ref = arguments.get("target", "")
    label = targets.get(ref)
    allowed = buttons(url, products)
    if name == "browser_click" and label in allowed and set(arguments) == {"target"}:
        return {"target": ref}, allowed[label]
    if name == "browser_type" and label and set(arguments) == {"target", "fixture"}:
        return {
            "target": ref,
            "text": field_value(label, arguments["fixture"]),
            "submit": label == "Password",
        }, INVENTORY if label == "Password" else url
    if (
        name == "browser_select_option"
        and label == "Sort products"
        and arguments.get("option") in SORT
    ):
        return {"target": ref, "values": [arguments["option"]]}, url
    raise ExplorationError("invalid_arguments")

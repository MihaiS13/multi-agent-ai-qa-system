"""Opt-in SauceDemo exploration. Only --full uses demo fixtures."""

import argparse
import asyncio
from time import monotonic

from ai_qa.mcp_integration import HOME, ExplorationError, Limits, explore


async def full_flow(browser):
    from ai_qa.mcp_integration.scope import (
        CART,
        DETAILS,
        DONE,
        INFO,
        INVENTORY,
        MESSAGES,
        REVIEW,
        SORT,
    )

    async def observe():
        return await browser.call("browser_snapshot", {})

    async def act(label, destination, fixture=None):
        state = await observe()
        args = {"target": state.ref(label)}
        name = "browser_click"
        if label == "Sort products":
            name = "browser_select_option"
            args["option"] = fixture
        elif fixture:
            name = "browser_type"
            args["fixture"] = fixture
        result = await browser.call(name, args)
        if result.url != destination:
            raise ExplorationError("unexpected_transition")
        print(label, "verified", flush=True)

    async def feedback(index):
        if MESSAGES[index] not in (await observe()).messages:
            raise ExplorationError("missing_feedback")

    for fixture, password, index in [
        ("SD-USER-01", "invalid", 2),
        ("SD-USER-02", "SD-USER-02", 3),
        ("SD-USER-01", "SD-USER-01", None),
    ]:
        await act("Username", HOME, fixture)
        await act("Password", HOME if index else INVENTORY, password)
        if index:
            await feedback(index)
    for option in SORT[::-1]:
        await act("Sort products", INVENTORY, option)
        state = await observe()
        prices = [float(x[1:]) for x in state.prices]
        names = list(dict.fromkeys(k for k, _ in state.targets if k.startswith("View details")))
        data = prices if option.startswith("Price") else names
        if len(data) != 6 or data != sorted(data, reverse=option in (SORT[1], SORT[3])):
            raise ExplorationError("sort_unconfirmed")
    await act("View details for Sauce Labs Backpack", DETAILS[4])
    await act("Add to cart", DETAILS[4])
    await act("Back to products", INVENTORY)
    await act("Cart", CART)
    if not (await observe()).prices:
        raise ExplorationError("missing_cart_item")
    await act("Remove", CART)
    if (await observe()).prices:
        raise ExplorationError("removal_unconfirmed")
    await act("Continue Shopping", INVENTORY)
    await act("Add to cart", INVENTORY)
    await act("Cart", CART)
    await act("Checkout", INFO)
    await act("Cancel", CART)
    for cancel in (True, False):
        await act("Checkout", INFO)
        for i, label in enumerate(("First Name", "Last Name", "Zip/Postal Code")):
            if cancel:
                await act("Continue", INFO)
                await feedback(4 + i)
            await act(label, INFO, "synthetic")
        await act("Continue", REVIEW)
        if len((await observe()).prices) < 4:
            raise ExplorationError("missing_review")
        if cancel:
            await act("Cancel", INVENTORY)
            await act("Cart", CART)
    await act("Finish", DONE)
    await feedback(7)
    await act("Back Home", INVENTORY)
    await act("Open Menu", INVENTORY)
    await act("Logout", HOME)
    if not (await observe()).login_ref:
        raise ExplorationError("logout_unconfirmed")
    await browser.call("browser_navigate_back", {})
    if not (await observe()).login_ref:
        raise ExplorationError("logout_unconfirmed")


async def run(full=False) -> int:
    started = monotonic()
    stage = "initialize"
    try:
        async with explore(
            "AG-004",
            authorized=True,
            limits=Limits(actions=110, total_seconds=240) if full else None,
        ) as browser:
            print("Initialized isolated Playwright MCP. SauceDemo scope ready.", flush=True)
            stage = "navigate"
            await browser.call("browser_navigate", {"url": HOME})
            print("Navigation verified.", flush=True)
            stage = "snapshot"
            snapshot = await browser.call("browser_snapshot", {})
            if not snapshot.login_ref or not {"textbox Username", "textbox Password"} <= set(
                snapshot.controls
            ):
                raise ExplorationError("missing_controls")
            print("Accessibility snapshot verified. Two login fields and Login button.", flush=True)
            stage = "empty_login"
            await browser.call("browser_click", {"target": snapshot.login_ref})
            stage = "feedback"
            after = await browser.call("browser_snapshot", {})
            if snapshot.username_required or not after.username_required:
                raise ExplorationError("feedback_unconfirmed")
            print("Observed username-required feedback after empty submission.", flush=True)
            if full:
                stage = "workflow"
                await full_flow(browser)
            stage = "cleanup"
    except ExplorationError as error:
        print(f"Smoke failed ({stage}, {error})")
        return 1
    print(f"Closed session. Smoke passed in {monotonic() - started:.2f}s.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    return asyncio.run(run(args.full))


if __name__ == "__main__":
    raise SystemExit(main())

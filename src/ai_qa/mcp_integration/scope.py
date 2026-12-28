"""Closed route graph and credential-free projection of SauceDemo snapshots."""

import re
from dataclasses import dataclass
from typing import Literal

from ai_qa.rag.fixtures import Found, lookup_execution_user, lookup_product

from .registry import ExplorationError
from .server import HOME

INVENTORY = HOME + "inventory.html"
CART = HOME + "cart.html"
INFO = HOME + "checkout-step-one.html"
REVIEW = HOME + "checkout-step-two.html"
DONE = HOME + "checkout-complete.html"
DETAILS = tuple(HOME + f"inventory-item.html?id={i}" for i in range(6))
ROUTES = (HOME, INVENTORY, CART, INFO, REVIEW, DONE, *DETAILS)
FIELDS = {"First Name": "Ada", "Last Name": "Tester", "Zip/Postal Code": "12345"}
SORT = ("Name (A to Z)", "Name (Z to A)", "Price (low to high)", "Price (high to low)")
BUTTONS = {
    HOME: {"Login": INVENTORY},
    INVENTORY: {"Add to cart": INVENTORY, "Remove": INVENTORY},
    CART: {"Remove": CART, "Continue Shopping": INVENTORY, "Checkout": INFO},
    INFO: {"Cancel": CART, "Continue": REVIEW},
    REVIEW: {"Cancel": INVENTORY, "Finish": DONE},
    DONE: {"Back Home": INVENTORY},
}
MESSAGES = (
    "Username is required",
    "Password is required",
    "Username and password do not match",
    "Sorry, this user has been locked out",
    "First Name is required",
    "Last Name is required",
    "Postal Code is required",
    "Thank you for your order",
    "You can only access",
)


@dataclass(frozen=True, slots=True)
class Observation:
    tool: str
    url: str
    targets: tuple[tuple[str, str], ...] = ()
    messages: tuple[str, ...] = ()
    prices: tuple[str, ...] = ()
    trust: Literal["untrusted"] = "untrusted"

    def ref(self, label: str, index: int = 0) -> str:
        matches = [ref for key, ref in self.targets if key == label]
        if not 0 <= index < len(matches):
            raise ExplorationError("missing_control")
        return matches[index]

    @property
    def login_ref(self) -> str | None:
        return dict(self.targets).get("Login")

    @property
    def controls(self) -> tuple[str, ...]:
        return tuple(
            (
                "textbox "
                if key in ("Username", "Password", *FIELDS)
                else "combobox "
                if key == "Sort products"
                else "button "
            )
            + key
            for key, _ in self.targets
        )

    @property
    def username_required(self) -> bool:
        return MESSAGES[0] in self.messages


def catalog() -> dict[str, str]:
    names = {}
    for i in range(1, 7):
        result = lookup_product("knowledge_base", f"SD-PROD-{i:02}")
        if not isinstance(result, Found):
            raise ExplorationError("fixture_error")
        names[result.record.name] = DETAILS[result.record.source_id]
    return names


def buttons(url: str, products: dict[str, str]) -> dict[str, str]:
    allowed = BUTTONS.get(url, {}).copy()
    if url in DETAILS:
        allowed.update({"Back to products": INVENTORY, "Add to cart": url, "Remove": url})
    if url == INVENTORY:
        allowed.update({"View details for " + name: dest for name, dest in products.items()})
    if url != HOME:
        allowed.update({"Open Menu": url, "Close Menu": url, "Logout": HOME, "Cart": CART})
    return allowed


def snapshot(text: str, url: str, products: dict[str, str]) -> Observation:
    if "### Snapshot" not in text:
        raise ExplorationError("invalid_snapshot")
    allowed = buttons(url, products)
    targets = []
    for role, label, ref in re.findall(
        r'(?m)^ *- (textbox|button|combobox) "([^"\n]+)" (?:\[active\] )?\[ref=(e[0-9]{1,6})\]',
        text,
    ):
        if role == "button":
            if re.fullmatch(r"Cart, (empty|[1-6] items?)", label):
                label = "Cart"
            if label not in allowed:
                continue
        elif role == "textbox":
            if not (
                url == HOME and label in ("Username", "Password") or url == INFO and label in FIELDS
            ):
                continue
        elif url != INVENTORY or label != "Sort products":
            continue
        targets.append((label, ref))
    if (
        len(dict((r, k) for k, r in targets)) != len(targets)
        or sum(k == "Login" for k, _ in targets) > 1
    ):
        raise ExplorationError("ambiguous_target")
    return Observation(
        "browser_snapshot",
        url,
        tuple(targets),
        tuple(m for m in MESSAGES if m in text),
        tuple(re.findall(r"\$\d{1,4}\.\d\d", text)) if url != HOME else (),
    )


def field_value(label: str, fixture: str) -> str:
    if label in FIELDS and fixture == "synthetic":
        return FIELDS[label]
    if label == "Password" and fixture == "invalid":
        return "invalid-demo-input"
    if label in ("Username", "Password") and fixture in ("SD-USER-01", "SD-USER-02"):
        result = lookup_execution_user("knowledge_base", fixture)
        if not isinstance(result, Found):
            raise ExplorationError("fixture_error")
        return (
            result.record.username
            if label == "Username"
            else result.record.password.get_secret_value()
        )
    raise ExplorationError("invalid_arguments")

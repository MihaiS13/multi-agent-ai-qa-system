"""Exact, offline lookup of the approved SauceDemo v1.1 fixture collections."""

import json
import stat
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator

from .loader import _unique_object
from .models import SourceFile, _Contract

# Canonical public JSON of the reviewed v1.1 files. Never hash passwords.
_PINS = {
    "users": "e63ab2e54252d778bbf94ea95736940b15c808b369a452f324e88fadc1f7b1ab",
    "products": "7b090d3d685b9803e1c27a9d138f4d3ae491f3edeefb71e1455fab3996473b00",
}
_Text = Annotated[str, Field(pattern=r"\S")]


class UserFixture(_Contract):
    """Public account information for test design."""

    id: str = Field(pattern=r"^SD-USER-[0-9]{2}$")
    username: _Text
    purpose: _Text


class ExecutionUser(UserFixture):
    """Keep local to authorized deterministic execution."""

    password: SecretStr = Field(exclude=True, repr=False)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: SecretStr) -> SecretStr:
        # JSON escapes can encode lone surrogates even in a valid UTF-8 file.
        text = value.get_secret_value()
        if not text.strip() or any(0xD800 <= ord(char) <= 0xDFFF for char in text):
            raise ValueError("Invalid credential")
        return value


class ProductFixture(_Contract):
    id: str = Field(pattern=r"^SD-PROD-[0-9]{2}$")
    source_id: int = Field(ge=0)
    name: _Text
    price_cents: int = Field(gt=0)
    description: _Text
    image_asset_id: str = Field(pattern=r"^[a-zA-Z0-9_-]+\.jpg$")
    image_source_url: _Text
    image_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class FixtureSource(SourceFile):
    commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    retrieved_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


class FixtureMetadata(_Contract):
    document_id: Literal["SD-DOC-USERS", "SD-DOC-PRODUCTS"]
    version: Literal["1.1"]
    stakeholder_authority: Literal["simulated"]
    trust: Literal["untrusted_reference"]
    deployment_status: Literal["unverified"]
    evidence_class: Literal["published_sample_data"]
    verification_status: Literal["source_verified"]
    source_refs: tuple[FixtureSource]
    provenance: _Text

    @field_validator("source_refs", mode="before")
    @classmethod
    def freeze_sources(cls, value: object) -> object:
        return tuple(value) if isinstance(value, list) else value


class _Users(FixtureMetadata):
    document_id: Literal["SD-DOC-USERS"]
    scope: _Text
    users: list[ExecutionUser] = Field(min_length=1, repr=False)


class _Products(FixtureMetadata):
    document_id: Literal["SD-DOC-PRODUCTS"]
    price_unit: _Text
    image_identity: _Text
    products: list[ProductFixture] = Field(min_length=1)


class Found[T](_Contract):
    status: Literal["found"] = "found"
    source_path: Literal["test_data/users.json", "test_data/products.json"]
    metadata: FixtureMetadata
    fingerprint: str = Field(pattern=r"^[a-f0-9]{64}$")
    record: T


class LookupFailure(_Contract):
    status: Literal["not_found", "invalid_fixture"]


type FixtureResult[T] = Found[T] | LookupFailure


def _read(root: str | Path, kind: Literal["users", "products"]) -> _Users | _Products:
    if not isinstance(root, (str, Path)) or not root:
        raise ValueError
    base = Path(root)
    if ".." in base.parts:
        raise ValueError
    base = base.absolute()
    directory = base / "test_data"
    path = directory / f"{kind}.json"
    for entry in (*reversed(base.parents), base, directory, path):
        if entry.is_symlink() or entry.is_junction():
            raise ValueError
    if not stat.S_ISREG(path.lstat().st_mode) or path.resolve(strict=True) != path:
        raise ValueError
    raw = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_unique_object)
    document = (_Users if kind == "users" else _Products).model_validate(raw)
    # Pin every public field, including membership, unique IDs, URL/asset pairs and hashes.
    public = document.model_dump(mode="json")
    public[kind].sort(key=lambda row: row["id"])
    payload = json.dumps(public, sort_keys=True, separators=(",", ":")).encode()
    if sha256(payload).hexdigest() != _PINS[kind]:
        raise ValueError
    return document


def _lookup[T: (ExecutionUser, ProductFixture)](
    root: str | Path, fixture_id: str, record_type: type[T]
) -> FixtureResult[T]:
    kind = "users" if record_type is ExecutionUser else "products"
    if type(fixture_id) is not str or not fixture_id.strip():
        return LookupFailure(status="invalid_fixture")
    try:
        document = _read(root, kind)
    except OSError, ValueError, RecursionError, OverflowError:
        # Never forward parser diagnostics, validation inputs or filesystem paths.
        return LookupFailure(status="invalid_fixture")
    records = document.users if isinstance(document, _Users) else document.products
    for record in records:
        if isinstance(record, record_type) and record.id == fixture_id:
            return Found[record_type](
                source_path=f"test_data/{kind}.json",
                metadata=FixtureMetadata.model_validate(
                    document.model_dump(include=set(FixtureMetadata.model_fields))
                ),
                fingerprint=_PINS[kind],
                record=record,
            )
    return LookupFailure(status="not_found")


def lookup_product(root: str | Path, fixture_id: str) -> FixtureResult[ProductFixture]:
    """Resolve an exact product ID from the complete approved catalog."""
    return _lookup(root, fixture_id, ProductFixture)


def lookup_user(root: str | Path, fixture_id: str) -> FixtureResult[UserFixture]:
    """Project the validated account into an independent credential-free result."""
    result = lookup_execution_user(root, fixture_id)
    if isinstance(result, LookupFailure):
        return result
    return Found[UserFixture].model_validate(result.model_dump())


def lookup_execution_user(root: str | Path, fixture_id: str) -> FixtureResult[ExecutionUser]:
    """Restricted to the future execution data manager. This function grants no permission."""
    return _lookup(root, fixture_id, ExecutionUser)

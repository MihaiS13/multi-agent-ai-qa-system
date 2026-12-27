"""Offline checks for exact lookup, collection integrity and credential isolation."""

import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import SecretStr

from ai_qa.rag import Found, UserFixture, chunk_documents, lookup_product, lookup_user
from ai_qa.rag.fixtures import lookup_execution_user

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"
USER = "SD-USER-01"
PRODUCT = "SD-PROD-01"


def sample(kind: str) -> dict:
    data = json.loads((ROOT / "test_data" / f"{kind}.json").read_bytes())
    for row in data.get("users", []):
        row["password"] = "private-marker"
    return data


def write(root: Path, kind: str, data: dict) -> None:
    path = root / "test_data" / f"{kind}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize("kind,count", [("users", 2), ("products", 6)])
def test_approved_records(kind: str, count: int) -> None:
    lookup = lookup_user if kind == "users" else lookup_product
    data = sample(kind)
    assert len(data[kind]) == count
    for row in data[kind]:
        row.pop("password", None)
        result = lookup(ROOT, row["id"])
        assert isinstance(result, Found)
        assert result == lookup(str(ROOT), row["id"])
        assert result.record.model_dump() == row
        assert result.metadata.version == "1.1"
        assert result.source_path == f"test_data/{kind}.json"
        assert result.metadata.model_dump(mode="json") == {
            key: data[key] for key in type(result.metadata).model_fields
        }
        assert type(result).model_validate_json(result.model_dump_json()) == result
        assert len(result.fingerprint) == 64


@pytest.mark.parametrize(
    "key", ["sd-user-01", "SD-USER-99", " SD-USER-01", PRODUCT, "../users.json"]
)
def test_exact(key: str) -> None:
    assert lookup_user(ROOT, key).model_dump() == {"status": "not_found"}
    assert lookup_product(ROOT, key.lower()).status == "not_found"


@pytest.mark.parametrize("key", [None, False, 1, {}, [], object(), "", " \t"])
def test_invalid_arguments(key: object) -> None:
    assert lookup_user(ROOT, key).model_dump() == {"status": "invalid_fixture"}


@pytest.mark.parametrize(
    "raw", [b"\xff", b"{", b"[]", b'{"users":[],"users":[]}', b'{"a":{"b":1,"b":2}}']
)
def test_unreadable(tmp_path: Path, raw: bytes) -> None:
    directory = tmp_path / "test_data"
    directory.mkdir()
    path = directory / "users.json"
    assert lookup_user(tmp_path, USER).status == "invalid_fixture"
    path.write_bytes(raw)
    assert lookup_user(tmp_path, USER).status == "invalid_fixture"


def test_duplicate_nested_in_otherwise_valid_document(tmp_path: Path) -> None:
    data = sample("users")
    write(tmp_path, "users", data)
    path = tmp_path / "test_data/users.json"
    path.write_text(json.dumps(data).replace('"purpose":', '"purpose":"other","purpose":', 1))
    assert lookup_user(tmp_path, USER).status == "invalid_fixture"


@pytest.mark.parametrize(
    "field,value",
    [
        ("price_cents", -1),
        ("price_cents", 0),
        ("price_cents", True),
        ("price_cents", 999.0),
        ("price_cents", "999"),
        ("price_cents", 1234),
        ("source_id", 0),
        ("source_id", False),
        ("id", PRODUCT),
        ("name", "Sauce Labs Bike Light"),
        ("description", "  "),
        ("image_asset_id", "../image.jpg"),
        ("image_source_url", "https://example.org"),
        ("image_sha256", "a" * 64),
        ("extra", 1),
    ],
)
def test_bad_unrequested_product_blocks_collection(
    tmp_path: Path, field: str, value: object
) -> None:
    data = sample("products")
    data["products"][-1][field] = value
    write(tmp_path, "products", data)
    assert lookup_product(tmp_path, PRODUCT).status == "invalid_fixture"
    assert lookup_product(tmp_path, "absent").status == "invalid_fixture"


@pytest.mark.parametrize(
    "field,value",
    [
        ("document_id", "SD-DOC-PRODUCTS"),
        ("version", "1.2"),
        ("trust", "trusted"),
        ("verification_status", "live_verified"),
        ("stakeholder_authority", "official"),
        ("deployment_status", "verified"),
        ("source_refs", []),
        ("scope", "changed"),
    ],
)
def test_bad_metadata(tmp_path: Path, field: str, value: object) -> None:
    data = sample("users")
    data[field] = value
    write(tmp_path, "users", data)
    assert lookup_user(tmp_path, USER).status == "invalid_fixture"


@pytest.mark.parametrize(
    "field,value",
    [("commit", "a" * 40), ("url", "main"), ("retrieved_on", "2026-02-30"), ("sha256", "b" * 64)],
)
def test_bad_pin(tmp_path: Path, field: str, value: str) -> None:
    data = sample("users")
    data["source_refs"][0][field] = value
    write(tmp_path, "users", data)
    assert lookup_user(tmp_path, USER).status == "invalid_fixture"


def test_credentials(
    tmp_path: Path, capsys: pytest.CaptureFixture, caplog: pytest.LogCaptureFixture
) -> None:
    data = sample("users")
    write(tmp_path, "users", data)
    public = lookup_user(tmp_path, USER)
    private = lookup_execution_user(tmp_path, USER)
    assert public == lookup_user(ROOT, USER)
    assert type(public.record) is UserFixture and not hasattr(public.record, "password")
    assert isinstance(private.record.password, SecretStr)
    assert private.record.password.get_secret_value() == "private-marker"
    assert public.model_dump() == private.model_dump()
    for result in (private, public):
        assert "password" not in result.model_dump_json(serialize_as_any=True)
        assert "private-marker" not in repr(result) + str(result) + result.model_dump_json()
    data["users"][0]["password"] = "replacement-marker"
    write(tmp_path, "users", data)
    assert lookup_user(tmp_path, USER) == public
    assert lookup_execution_user(tmp_path, USER) != private
    del data["users"][1]["purpose"]
    write(tmp_path, "users", data)
    assert lookup_execution_user(tmp_path, USER).model_dump() == {"status": "invalid_fixture"}
    assert capsys.readouterr() == ("", "") and not caplog.records


@pytest.mark.parametrize(
    "change",
    [
        {"password": ""},
        {"password": " "},
        {"password": 123},
        {"password": "\ud800"},
        {"id": USER},
        {"username": "standard_user"},
        {"purpose": "private-marker"},
    ],
)
def test_invalid_second_user(tmp_path: Path, change: dict) -> None:
    data = sample("users")
    data["users"][1].update(change)
    write(tmp_path, "users", data)
    assert lookup_user(tmp_path, USER).model_dump_json() == '{"status":"invalid_fixture"}'


def test_filesystem(tmp_path: Path) -> None:
    write(tmp_path, "users", sample("users"))
    with patch.object(Path, "read_bytes") as read:
        for root in (tmp_path / "test_data" / "..", None, ""):
            assert lookup_user(root, USER).status == "invalid_fixture"
        with patch.object(Path, "is_symlink", return_value=True):
            assert lookup_user(tmp_path, USER).status == "invalid_fixture"
        read.assert_not_called()
    with patch.object(Path, "read_bytes", side_effect=PermissionError("private-marker")):
        assert lookup_user(tmp_path, USER).model_dump() == {"status": "invalid_fixture"}
    (tmp_path / "test_data/products.json").mkdir()
    assert lookup_product(tmp_path, PRODUCT).status == "invalid_fixture"


def test_linked_directory(tmp_path: Path) -> None:
    base = tmp_path / "kb"
    base.mkdir()
    write(tmp_path, "users", sample("users"))
    link = base / "test_data"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(tmp_path / "test_data"), str(link))
    else:
        link.symlink_to(tmp_path / "test_data", target_is_directory=True)
    try:
        assert lookup_user(base, USER).status == "invalid_fixture"
    finally:
        link.rmdir() if os.name == "nt" else link.unlink()


def test_markdown_isolation() -> None:
    original = Path.read_bytes

    def read(path: Path) -> bytes:
        assert path.suffix == ".md"
        return original(path)

    with patch.object(Path, "read_bytes", read):
        assert any("SD-DOC-PRODUCTS" in c.source_refs for c in chunk_documents(ROOT))

"""Offline contract tests for the SauceDemo Markdown loader."""

import json
import os
import stat
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from ai_qa.rag import DocumentLoadError, LoadedDocument, MetadataError, load_documents

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"
COMMIT = "a" * 40
URL = f"https://github.com/saucelabs/sample-app-web/blob/{COMMIT}/src/pages/Login.jsx"


def metadata(key: str = "TEST") -> dict:
    return {
        "document_id": f"SD-DOC-{key}",
        "version": "1.1",
        "stakeholder_authority": "simulated",
        "trust": "untrusted_reference",
        "deployment_status": "unverified",
        "evidence_class": "project_guidance",
        "verification_status": "proposed",
        "source_refs": ["docs/PROJECT_PLAN.md"],
        "section_overrides": {},
    }


def overview() -> dict:
    return metadata("OV") | {
        "source_catalog": {
            "commit": COMMIT,
            "retrieved_on": "2026-12-26",
            "files": {"Login": {"url": URL, "sha256": "b" * 64}},
        }
    }


def write(path: Path, meta: dict, body: str = "# Guide\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(f"---\r\n{json.dumps(meta)}\r\n---\r\n{body}".encode())


def test_approved_corpus() -> None:
    original = Path.read_bytes
    reads = []

    def record(path: Path) -> bytes:
        assert path.suffix == ".md"
        reads.append(path)
        return original(path)

    with patch.object(Path, "read_bytes", record):
        docs = load_documents(ROOT)
    assert len(docs) == len(reads) == 8
    assert [doc.source_path for doc in docs] == sorted(p.name for p in ROOT.glob("*.md"))
    by_id = {doc.metadata.document_id: doc for doc in docs}
    assert set(by_id) == {
        f"SD-DOC-{key}" for key in ("OV", "AC", "FS", "REQ", "BR", "TEST", "WF", "ISSUES")
    }
    for doc in docs:
        assert doc.metadata.version == "1.1"
        assert doc.metadata.trust == "untrusted_reference"
        assert doc.metadata.deployment_status == "unverified"
        assert doc.metadata.stakeholder_authority == "simulated"
        assert doc.content.startswith("\n# SauceDemo")
        assert LoadedDocument.model_validate_json(doc.model_dump_json()) == doc
    assert sum(len(d.metadata.section_overrides) for d in docs) == 7
    ac = by_id["SD-DOC-AC"]
    assert "SD-DOC-PRODUCTS" in ac.metadata.section_overrides["SD-AC-007"].source_refs
    assert ac.metadata.evidence_class == "simulated_criterion"
    source = ac.resolved_sources["InventoryData"]
    assert source.catalog_version == "1.1"
    assert source.commit in source.url and len(source.sha256) == 64
    assert len(by_id["SD-DOC-OV"].resolved_sources) == 10


@pytest.mark.parametrize("root", [None, 42, False, object(), b"private-marker", [], {}])
def test_unsupported_root_is_sanitized(root: object) -> None:
    with pytest.raises(DocumentLoadError) as caught:
        load_documents(root)
    assert str(caught.value) == "invalid_root: '.'"
    assert caught.value.__context__ is None


def test_provenance_is_read_only_after_loading_and_round_trip(tmp_path: Path) -> None:
    meta = overview()
    meta["section_overrides"] = {"Guide": {"source_refs": ["Login"]}}
    write(tmp_path / "guide.md", meta)
    (original,) = load_documents(tmp_path)
    encoded = original.model_dump_json()
    snapshot = original.model_dump()
    assert snapshot == json.loads(encoded)
    assert snapshot["metadata"] == meta
    for doc in (
        original,
        LoadedDocument.model_validate(snapshot),
        LoadedDocument.model_validate_json(encoded),
    ):
        data = doc.metadata
        overrides = data.section_overrides
        override = overrides["Guide"]
        files = data.source_catalog.files
        with pytest.raises(TypeError):
            data.source_refs[0] = "Login"
        with pytest.raises(TypeError):
            override.source_refs[0] = "unknown"
        with pytest.raises(ValidationError, match="frozen_instance"):
            override.verification_status = "source_verified"
        with pytest.raises(TypeError):
            overrides["Guide"] = override.model_copy(
                update={"verification_status": "source_verified"}
            )
        with pytest.raises(TypeError):
            del files["Login"]
        with pytest.raises(ValidationError, match="frozen_instance"):
            files["Login"].sha256 = "a" * 64
        with pytest.raises(TypeError):
            del doc.resolved_sources["Login"]
        with pytest.raises(ValidationError, match="frozen_instance"):
            doc.resolved_sources["Login"].commit = "b" * 40
        assert doc.model_dump_json() == encoded
    snapshot["metadata"]["source_refs"].clear()
    snapshot["metadata"]["section_overrides"]["Guide"]["source_refs"].clear()
    snapshot["metadata"]["source_catalog"]["files"].clear()
    snapshot["resolved_sources"].clear()
    assert original.model_dump_json() == encoded


def test_body_order_forward_references_and_fixture_exclusion(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = "\r\n# Café — 日本語  \r\n\n---\n[fixture](test_data/users.json)\n\t"
    write(tmp_path / "z.md", overview())
    write(
        tmp_path / "a" / "guide.MD",
        metadata() | {"source_refs": ["SD-DOC-OV", "Login", "SD-DOC-USERS"]},
        body,
    )
    write(tmp_path / "b.md", metadata("B"))
    fixtures = tmp_path / "test_data"
    fixtures.mkdir()
    for name in ("users.json", "products.json"):
        (fixtures / name).write_bytes(b"private-marker\xff")
    monkeypatch.chdir(tmp_path)
    docs = load_documents(".")
    assert docs == load_documents(tmp_path)
    assert [d.source_path for d in docs] == ["a/guide.MD", "b.md", "z.md"]
    assert docs[0].content == body
    assert docs[0].resolved_sources["Login"].url == URL
    assert all("private-marker" not in d.model_dump_json() for d in docs)


@pytest.mark.parametrize(
    ("payload", "category"),
    [
        (b"# Plain markdown", "invalid_front_matter"),
        (b"---\n{}\n# no end", "invalid_front_matter"),
        (b"---\nnot: json\n---\nbody", "invalid_json"),
        (b'---\n{"name":1,"name":2}\n---\nbody', "duplicate_key"),
        (b'---\n{"a":{"key":1,"key":2}}\n---\nbody', "duplicate_key"),
        (b"---\n[]\n---\nbody", "invalid_metadata"),
        (b"---\n{}\n---\n\xff", "invalid_utf8"),
        (b"---\n{}\n---", "empty_body"),
        (b"---\n{}\n---\n  \t\r\n", "empty_body"),
    ],
)
def test_bad_files(tmp_path: Path, payload: bytes, category: str) -> None:
    (tmp_path / "file.md").write_bytes(payload)
    with pytest.raises(DocumentLoadError) as caught:
        load_documents(tmp_path)
    assert caught.value.category == category
    assert caught.value.source_path == "file.md"


@pytest.mark.parametrize("key", list(metadata()))
def test_required_metadata(tmp_path: Path, key: str) -> None:
    meta = metadata()
    del meta[key]
    write(tmp_path / "missing.md", meta)
    with pytest.raises(MetadataError, match="invalid_metadata"):
        load_documents(tmp_path)


@pytest.mark.parametrize(
    "changes",
    [
        {"document_id": " "},
        {"version": 1.1},
        {"version": " "},
        {"unknown": "value"},
        {"trust": "trusted"},
        {"stakeholder_authority": "official"},
        {"deployment_status": "verified"},
        {"evidence_class": "official_requirement"},
        {"verification_status": "live_verified"},
        {"verification_status": "source_verified"},
        {"evidence_class": "source_observation", "verification_status": "source_verified"},
        {"source_refs": []},
        {"source_refs": [""]},
        {"source_refs": ["SD-DOC-UNKNOWN"]},
        {"source_refs": ["Login"]},
        {"source_refs": ["docs/unknown.md"]},
        {"source_refs": ["docs/../private.md"]},
        {"source_refs": ["C:\\private.md"]},
        {"source_refs": ["https://example.com"]},
        {"source_refs": ["SD-DOC-TEST"]},
        {"source_refs": ["SD-DOC-OV", "SD-DOC-OV"]},
        {"document_id": "SD-DOC-USERS"},
        {"source_catalog": None},
        {"source_catalog": overview()["source_catalog"]},
    ],
)
def test_invalid_provenance(tmp_path: Path, changes: dict) -> None:
    write(tmp_path / "bad.md", metadata() | changes)
    with pytest.raises(MetadataError):
        load_documents(tmp_path)


@pytest.mark.parametrize(
    "case", ["date", "hash", "branch", "traversal", "commit", "alias", "duplicate"]
)
def test_invalid_pins(tmp_path: Path, case: str) -> None:
    meta = overview()
    catalog = meta["source_catalog"]
    file = catalog["files"]["Login"]
    if case == "date":
        catalog["retrieved_on"] = "2026-02-30"
    elif case == "hash":
        file["sha256"] = "invalid"
    elif case == "branch":
        file["url"] = URL.replace(COMMIT, "main")
    elif case == "traversal":
        file["url"] = URL.replace("pages", "..")
    elif case == "commit":
        catalog["commit"] = "c" * 40
    elif case == "alias":
        catalog["files"]["SD-DOC-TEST"] = catalog["files"].pop("Login")
    else:
        catalog["files"]["Other"] = file
    write(tmp_path / "overview.md", meta)
    with pytest.raises(MetadataError):
        load_documents(tmp_path)


@pytest.mark.parametrize(
    "override",
    [
        {},
        {"verification_status": None},
        {"trust": "trusted"},
        {"stakeholder_authority": "official"},
        {"deployment_status": "verified"},
        {"source_refs": ["unknown"]},
        {"source_refs": []},
        {"evidence_class": "source_inventory"},
        {"verification_status": "source_verified"},
        {
            "evidence_class": "source_observation",
            "verification_status": "source_verified",
            "source_refs": ["Login"],
        },
    ],
)
def test_cannot_relabel_requirement(tmp_path: Path, override: dict) -> None:
    write(tmp_path / "catalog.md", overview())
    meta = metadata("REQ") | {
        "evidence_class": "simulated_requirement",
        "verification_status": "unverified",
        "section_overrides": {"SD-REQ-001": override},
    }
    write(tmp_path / "req.md", meta, "## SD-REQ-001 — Example")
    with pytest.raises(MetadataError):
        load_documents(tmp_path)


@pytest.mark.parametrize(
    ("target", "body"),
    [
        ("Missing", "# Other"),
        ("Repeat", "## Repeat\n### Repeat"),
        ("SD-REQ-001", "## SD-REQ-001 First\n## SD-REQ-001 Second"),
        ("Fake", "```md\n## Fake\n```\n~~~\n## Fake\n~~~"),
        ("SD-REQ-001 First", "## SD-REQ-001 First"),
    ],
)
def test_override_must_match_exactly_one_heading(tmp_path: Path, target: str, body: str) -> None:
    write(
        tmp_path / "bad.md",
        metadata("REQ")
        | {
            "evidence_class": "simulated_requirement",
            "verification_status": "unverified",
            "section_overrides": {target: {"source_refs": ["docs/PROJECT_PLAN.md"]}},
        },
        body,
    )
    with pytest.raises(MetadataError, match="override"):
        load_documents(tmp_path)


def test_scoped_overrides_do_not_leak_to_siblings(tmp_path: Path) -> None:
    meta = overview()
    meta["section_overrides"] = {
        "Source": {
            "evidence_class": "source_observation",
            "verification_status": "source_verified",
            "source_refs": ["Login"],
        },
        "Child": {"source_refs": ["Login"]},
        "Sibling": {"source_refs": ["docs/PROJECT_PLAN.md"]},
    }
    write(tmp_path / "a.md", meta, "# Intro\n## Source ##\n### Child\n## Sibling")
    (doc,) = load_documents(tmp_path)
    assert doc.metadata.section_overrides["Child"].evidence_class is None
    assert doc.metadata.verification_status == "proposed"
    meta["section_overrides"]["Child"]["source_refs"] = ["docs/PROJECT_PLAN.md"]
    write(tmp_path / "a.md", meta, "# Intro\n## Source\n### Child\n## Sibling")
    with pytest.raises(MetadataError, match="missing_source_pin"):
        load_documents(tmp_path)


def test_all_or_nothing(tmp_path: Path) -> None:
    write(tmp_path / "a.md", metadata())
    write(tmp_path / "z.md", metadata())
    with pytest.raises(MetadataError, match="duplicate_document_id"):
        load_documents(tmp_path)
    write(tmp_path / "z.md", metadata("Z") | {"source_refs": ["private-marker"]}, "private-body")
    with pytest.raises(MetadataError) as caught:
        load_documents(tmp_path)
    assert str(caught.value) == "unresolved_reference: 'z.md'"


def test_invalid_directories(tmp_path: Path) -> None:
    file = tmp_path / "doc.md"
    file.touch()
    for root in (tmp_path / "absent", file, tmp_path / "other" / ".."):
        with pytest.raises(DocumentLoadError) as caught:
            load_documents(root)
        assert str(tmp_path) not in str(caught.value)
    with (
        patch.object(Path, "iterdir", side_effect=PermissionError("private-marker")),
        pytest.raises(DocumentLoadError, match="discovery_failed"),
    ):
        load_documents(tmp_path)


def test_empty_corpus(tmp_path: Path) -> None:
    with pytest.raises(DocumentLoadError, match="empty_corpus"):
        load_documents(tmp_path)


def test_sanitized_errors(tmp_path: Path) -> None:
    write(tmp_path / "bad.md", metadata() | {"private-marker": "private-value"}, "private-body")
    with pytest.raises(MetadataError) as caught:
        load_documents(tmp_path)
    assert str(caught.value) == "invalid_metadata: 'bad.md'"
    assert caught.value.__context__ is None
    with (
        patch.object(Path, "read_bytes", side_effect=PermissionError("private-marker")),
        pytest.raises(DocumentLoadError) as caught,
    ):
        load_documents(tmp_path)
    assert str(caught.value) == "read_failed: 'bad.md'"
    assert caught.value.__context__ is None


def test_document_class_cannot_be_changed_to_static_evidence(tmp_path: Path) -> None:
    write(tmp_path / "overview.md", overview())
    write(
        tmp_path / "bad.md",
        metadata("REQ")
        | {
            "evidence_class": "source_observation",
            "verification_status": "source_verified",
            "source_refs": ["Login"],
        },
    )
    with pytest.raises(MetadataError, match="invalid_classification"):
        load_documents(tmp_path)


def test_pinned_reference_does_not_change_default_evidence(tmp_path: Path) -> None:
    write(tmp_path / "overview.md", overview())
    meta = metadata("REQ") | {
        "evidence_class": "simulated_requirement",
        "verification_status": "unverified",
        "source_refs": ["Login"],
    }
    write(tmp_path / "a.md", meta, "# SD-REQ-001 Example")
    doc = load_documents(tmp_path)[0]
    assert doc.metadata.verification_status == "unverified"
    assert doc.metadata.evidence_class == "simulated_requirement"
    assert doc.resolved_sources["Login"].url == URL
    meta["section_overrides"]["Example"] = {
        "evidence_class": "source_observation",
        "verification_status": "source_verified",
    }
    write(tmp_path / "a.md", meta, "# SD-REQ-001 Example\n## Example")
    with pytest.raises(MetadataError, match="invalid_classification"):
        load_documents(tmp_path)


@pytest.mark.parametrize("kind", [stat.S_IFLNK, stat.S_IFIFO])
def test_unsafe_markdown_entries_never_opened(tmp_path: Path, kind: int) -> None:
    # Windows may restrict file symlink creation. Simulate lstat for these two file types.
    path = tmp_path / "unsafe.md"
    path.touch()
    original = Path.lstat

    def file_info(entry: Path) -> os.stat_result:
        if entry == path:
            return os.stat_result((kind,) + (0,) * 9)
        return original(entry)

    with (
        patch.object(Path, "lstat", file_info),
        patch.object(Path, "read_bytes") as read,
        pytest.raises(DocumentLoadError, match="unsafe_"),
    ):
        load_documents(tmp_path)
    read.assert_not_called()


@pytest.mark.parametrize("directory", [True, False])
def test_resolution_change_before_access(tmp_path: Path, directory: bool) -> None:
    root = tmp_path / "kb"
    path = root / "nested" / "file.md"
    write(path, metadata())
    original = Path.resolve
    calls = 0

    def redirected(entry: Path, strict: bool = False) -> Path:
        nonlocal calls
        if directory and entry == path.parent:
            return tmp_path
        if not directory and entry == path:
            calls += 1
            if calls == 2:
                return tmp_path / "outside.md"
        return original(entry, strict=strict)

    with (
        patch.object(Path, "resolve", redirected),
        patch.object(Path, "read_bytes") as read,
        pytest.raises(DocumentLoadError, match="unsafe_link"),
    ):
        load_documents(root)
    read.assert_not_called()


def test_directory_link_escape(tmp_path: Path) -> None:
    root = tmp_path / "kb"
    root.mkdir()
    outside = tmp_path / "outside"
    write(outside / "secret.md", metadata())
    link = root / "alias"
    if os.name == "nt":
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    else:
        link.symlink_to(outside, target_is_directory=True)
    try:
        with pytest.raises(DocumentLoadError, match="unsafe_link"):
            load_documents(root)
        with pytest.raises(DocumentLoadError, match="unsafe_root"):
            load_documents(link)
    finally:
        link.rmdir() if os.name == "nt" else link.unlink()

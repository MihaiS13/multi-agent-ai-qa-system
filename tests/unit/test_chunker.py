"""Corpus integration and focused section splitting checks."""

import json
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from ai_qa.rag import (
    ChunkingConfig,
    DocumentChunk,
    DocumentLoadError,
    MetadataError,
    chunk_documents,
    load_documents,
)

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"


def write(root: Path, body: str, **changes: object) -> None:
    meta = dict(
        document_id="SD-DOC-TEST",
        version="1.1",
        stakeholder_authority="simulated",
        trust="untrusted_reference",
        deployment_status="unverified",
        evidence_class="project_guidance",
        verification_status="proposed",
        source_refs=["docs/PROJECT_PLAN.md"],
        section_overrides={},
    )
    meta.update(changes)
    (root / "guide.md").write_bytes(f"---\n{json.dumps(meta)}\n---\n{body}".encode())


def test_complete_corpus() -> None:
    chunks = chunk_documents(ROOT)
    assert chunks == chunk_documents(str(ROOT))
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    docs = load_documents(ROOT)
    assert list(dict.fromkeys(c.source_path for c in chunks)) == [d.source_path for d in docs]
    expected = Counter(
        f"SD-{kind}-{n:03}"
        for kind, count in {"REQ": 16, "FS": 16, "AC": 29, "BR": 10, "WF": 9}.items()
        for n in range(1, count + 1)
    )
    assert len(expected) == 80
    assert Counter(c.record_id for c in chunks if c.record_id) == expected + Counter(
        {"SD-DATA-01": 1}
    )
    for doc in docs:
        cursor = 0
        for index, c in enumerate(item for item in chunks if item.source_path == doc.source_path):
            assert c.sequence == index
            assert c.document_id == doc.metadata.document_id and c.version == "1.1"
            assert c.source_path.endswith(".md")
            assert c.content == doc.content[c.start : c.end]
            assert c.content.strip() and len(c.content) <= 1200
            assert cursor - c.start in (0, 100) and cursor < c.end
            cursor = c.end
            assert DocumentChunk.model_validate_json(c.model_dump_json()) == c
            assert DocumentChunk.model_validate(c.model_dump()) == c
            assert c.trust == "untrusted_reference"
            assert c.stakeholder_authority == "simulated"
            assert c.deployment_status == "unverified"
        assert cursor == len(doc.content)


def test_effective_sources_do_not_elevate_evidence() -> None:
    chunks = chunk_documents(ROOT)
    ac = next(c for c in chunks if c.record_id == "SD-AC-007")
    assert ac.evidence_class == "simulated_criterion" and ac.verification_status == "unverified"
    assert "SD-DOC-PRODUCTS" in ac.source_refs
    assert set(ac.resolved_sources) == {"InventoryData"}
    with pytest.raises(TypeError):
        del ac.resolved_sources["InventoryData"]
    login = next(c for c in chunks if c.evidence_class == "source_observation")
    assert login.verification_status == "source_verified"
    assert (
        login.source_refs == ("Login",)
        and login.resolved_sources["Login"].commit in login.resolved_sources["Login"].url
    )
    assert any(
        c.evidence_class == "assumption" and c.verification_status == "unverified" for c in chunks
    )
    assert all(
        not c.resolved_sources
        for c in chunks
        if c.evidence_class == "project_guidance" and c.document_id == "SD-DOC-TEST"
    )


@pytest.mark.parametrize("fence", ["```", "~~~"])
def test_scopes_and_fences(tmp_path: Path, fence: str) -> None:
    intro = "Intro é\r\n"
    child = f"### Child ##\n{fence}md\n# Fake\n{fence}\n" + "z" * 100 + "\n"
    body = intro + "# Guide\n## SD-DATA-01 Example\n" + child + "## Sibling\nend"
    write(
        tmp_path,
        body,
        section_overrides={
            "SD-DATA-01": {
                "evidence_class": "synthetic_example",
                "verification_status": "unverified",
            },
            "Child": {"source_refs": ["SD-DOC-USERS"]},
        },
    )
    (tmp_path / "fixture.json").write_text("invalid fixture")
    chunks = chunk_documents(tmp_path, ChunkingConfig(chunk_size=40, overlap=6))
    assert chunks[0].headings == () and chunks[0].content == intro
    assert chunks[2].source_refs == ("docs/PROJECT_PLAN.md",)
    for c in chunks[3:-1]:
        assert c.headings == ("Guide", "SD-DATA-01 Example", "Child")
        assert c.record_id == "SD-DATA-01"
        assert c.source_refs == ("SD-DOC-USERS",)
        assert c.evidence_class == "synthetic_example"
        assert c.content == body[c.start : c.end]
    assert chunks[3].start == body.index(child)
    assert chunks[-2].end == chunks[-1].start
    assert chunks[-1].content == "## Sibling\nend"
    assert chunks[-1].record_id is None and chunks[-1].verification_status == "proposed"
    assert chunks[-1].source_refs == chunks[0].source_refs


@pytest.mark.parametrize("overlap", [0, 3, 9])
def test_hard_split(tmp_path: Path, overlap: int) -> None:
    body = "0123456789" * 5
    write(tmp_path, body)
    chunks = chunk_documents(tmp_path, ChunkingConfig(chunk_size=10, overlap=overlap))
    assert chunks[0].start == 0 and chunks[-1].end == len(body)
    for prev, c in zip(chunks, chunks[1:], strict=False):
        assert c.start == prev.end - overlap
        assert c.end > prev.end
        assert c.content == body[c.start : c.end] and len(c.content) <= 10


def test_paragraph_and_whitespace(tmp_path: Path) -> None:
    write(tmp_path, "first paragraph\n\nnext paragraph" + " " * 70 + "end")
    chunks = chunk_documents(tmp_path, ChunkingConfig(chunk_size=22, overlap=4))
    assert chunks[0].content == "first paragraph\n\n"
    assert all(c.content.strip() for c in chunks)
    assert "".join(
        c.content[max(0, prev.end - c.start) :] for prev, c in zip(chunks, chunks[1:], strict=False)
    ).split() == ["next", "paragraph", "end"]


@pytest.mark.parametrize("body", ["", " \n\t"])
def test_empty(tmp_path: Path, body: str) -> None:
    write(tmp_path, body)
    with pytest.raises(DocumentLoadError, match="empty_body"):
        chunk_documents(tmp_path)


@pytest.mark.parametrize(
    ("size", "overlap"), [(0, 0), (-1, 0), (1, -1), (10, 10), (10, 11), (True, 0), (10, 0.5)]
)
def test_bad_config(size: int, overlap: int) -> None:
    with pytest.raises(ValidationError):
        ChunkingConfig(chunk_size=size, overlap=overlap)


def test_fresh_load_and_ids(tmp_path: Path) -> None:
    ids = set()
    for body, version in [("A", "1.1"), ("B", "1.1"), ("B", "1.2")]:
        write(tmp_path, body, version=version)
        ids.add(chunk_documents(tmp_path)[0].chunk_id)
    ids.add(chunk_documents(tmp_path, ChunkingConfig(overlap=0))[0].chunk_id)
    assert len(ids) == 4
    with pytest.raises(ValidationError):
        chunk_documents(tmp_path, ChunkingConfig().model_copy(update={"overlap": 1200}))
    write(tmp_path, "B", trust="trusted")
    with pytest.raises(MetadataError):
        chunk_documents(tmp_path)


@pytest.mark.parametrize("change", [{"end": 0}, {"start": 1}, {"source_refs": ["SD-DOC-OV"]}])
def test_invalid_chunk(change: dict) -> None:
    chunk = next(c for c in chunk_documents(ROOT) if c.record_id == "SD-BR-009")
    with pytest.raises(ValidationError):
        DocumentChunk.model_validate(chunk.model_dump() | change)

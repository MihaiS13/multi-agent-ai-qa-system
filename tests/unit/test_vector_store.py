"""Real temporary Chroma collections with deterministic vectors and no ML stack."""

import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

import pytest

from ai_qa.rag import chunk_documents
from ai_qa.rag.embeddings import EmbeddingProfile
from ai_qa.rag.embeddings.provider import BatchProvider
from ai_qa.rag.vector_store import ChromaStore, StoreError

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"
chroma = pytest.mark.skipif(find_spec("chromadb") is None, reason="install vectorstore extra")


class Fake:
    profile = EmbeddingProfile(model_id="offline", revision="1", dimensions=2, max_tokens=256)

    def count(self, text: str) -> int:
        return len(text.split()) + 2

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [[0.6, 0.8] for _ in texts]


def write(root: Path, key: str, content: str) -> Path:
    meta = dict(
        document_id="SD-DOC-" + key,
        version="1.1",
        stakeholder_authority="simulated",
        trust="untrusted_reference",
        deployment_status="unverified",
        evidence_class="project_guidance",
        verification_status="proposed",
        source_refs=["docs/PROJECT_PLAN.md"],
        section_overrides={},
    )
    path = root / (key + ".md")
    path.write_text(f"---\n{json.dumps(meta)}\n---\n# Guide\n{content}", encoding="utf-8")
    return path


def test_missing_dependency(tmp_path: Path) -> None:
    with (
        patch.dict(sys.modules, {"chromadb": None}),
        pytest.raises(StoreError, match="missing_chromadb"),
    ):
        ChromaStore(tmp_path, Fake.profile)


@chroma
def test_fresh_process_reopens_index(tmp_path: Path) -> None:
    write(tmp_path, "A", "persistent")
    with ChromaStore(tmp_path, Fake.profile) as store:
        store.index(tmp_path, BatchProvider(Fake()))
        (key,) = store.records()
    code = """
import sys
from ai_qa.rag.embeddings import EmbeddingProfile
from ai_qa.rag.vector_store import ChromaStore
with ChromaStore(sys.argv[1], EmbeddingProfile.model_validate_json(sys.argv[2])) as store:
    assert store.get(sys.argv[3]).content.endswith('persistent')
"""
    subprocess.run(
        [sys.executable, "-c", code, str(tmp_path), Fake.profile.model_dump_json(), key], check=True
    )


@chroma
def test_parent_overlap_is_preserved(tmp_path: Path) -> None:
    write(tmp_path, "A", "a" * 1400)
    with ChromaStore(tmp_path, Fake.profile) as store:
        provider = BatchProvider(Fake())
        store.index(tmp_path, provider)
        assert store.index(tmp_path, provider).count == 2
        left, right = sorted(store.records().values(), key=lambda r: r.parent.start)
        assert left.parent.end - right.parent.start == 100
        assert left.embedding.fragment_id != right.embedding.fragment_id


def test_smoke_requires_opt_in() -> None:
    from scripts import vector_store_smoke

    with patch.object(sys, "argv", ["vector_store_smoke.py"]), pytest.raises(SystemExit) as caught:
        vector_store_smoke.main()
    assert caught.value.code == 2


def test_storage(tmp_path: Path) -> None:
    for root in ("", None, tmp_path / "nested" / "..", tmp_path.anchor):
        with pytest.raises(StoreError, match="unsafe_storage"):
            ChromaStore(root, Fake.profile)
    with patch.object(Path, "is_symlink", return_value=True), pytest.raises(StoreError):
        ChromaStore(tmp_path, Fake.profile)
    unmanaged = tmp_path / "ai-qa-saucedemo-v1"
    unmanaged.mkdir()
    with pytest.raises(StoreError) as caught:
        ChromaStore(tmp_path, Fake.profile)
    assert str(tmp_path) not in str(caught.value) and not list(unmanaged.iterdir())


@chroma
def test_corpus_round_trip(tmp_path: Path) -> None:
    provider = BatchProvider(Fake())
    parents = {c.chunk_id: c for c in chunk_documents(ROOT)}
    with ChromaStore(tmp_path, provider.profile) as store:
        assert store.inspect().state == "empty"
        with pytest.raises(StoreError, match="not_ready"):
            store.check_query(provider.embed_query("test"))
        assert store._collection().configuration_json["embedding_function"] == {"type": "legacy"}
        with patch(
            "chromadb.api.types.DefaultEmbeddingFunction.__call__", side_effect=AssertionError
        ) as implicit:
            status = store.index(ROOT, provider)
            assert status == store.index(ROOT, provider)
            implicit.assert_not_called()
        rows = store.records()
        assert {r.parent.chunk_id for r in rows.values()} == parents.keys()
        assert len(rows) == status.count
        assert any(r.parent.resolved_sources for r in rows.values())
        for row in rows.values():
            assert row.parent == parents[row.embedding.chunk_id]
            assert row.parent.source_path.endswith(".md")
        assert store.get("absent") is None
        store.check_query(provider.embed_query("test"))
    with ChromaStore(tmp_path, provider.profile) as store:
        assert store.records() == rows
        key = next(iter(rows))
        assert store.get(key) == rows[key]
        other = BatchProvider(Fake())
        other._profile = provider.profile.model_copy(update={"revision": "2"})
        with pytest.raises(StoreError, match="incompatible_profile"):
            store.index(ROOT, other)
        with pytest.raises(StoreError, match="incompatible_profile"):
            store.check_query(
                provider.embed_query("test").model_copy(update={"profile": other.profile})
            )
    with pytest.raises(StoreError, match="incompatible_collection"):
        ChromaStore(tmp_path, other.profile)


@chroma
def test_replace_recover_rebuild(tmp_path: Path) -> None:
    provider = BatchProvider(Fake())
    root = tmp_path / "kb"
    root.mkdir()
    write(root, "A", "repeat " * 500)
    removed = write(root, "B", "obsolete")
    (root / "users.json").write_text("private-marker")
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(root, provider)
        old = store.records()
        assert len(old) > 2
        assert all("private-marker" not in r.content for r in old.values())
        removed.unlink()
        write(root, "A", "current")
        assert store.index(root, provider).count == 1
        assert old.keys().isdisjoint(store.records())
        write(root, "A", "changed")
        with (
            patch.object(
                type(store._collection()), "upsert", side_effect=RuntimeError("private-marker")
            ),
            pytest.raises(StoreError) as caught,
        ):
            store.index(root, provider)
        assert str(caught.value) == "index_failed" and caught.value.__context__ is None
        assert store.inspect().state == "incomplete"
    with ChromaStore(tmp_path, provider.profile) as store:
        with pytest.raises(StoreError, match="not_ready"):
            store.records()
        assert store.index(root, provider).state == "ready"
        before = store.records()
        unrelated = store._client.create_collection("other-app", embedding_function=None)
        unrelated.add(ids=["other"], embeddings=[[1.0, 0.0]])
        with pytest.raises(StoreError, match="confirmation_required"):
            store.rebuild(root, provider)
        assert store.rebuild(root, provider, confirm=True).count == 1
        assert store.records() == before and unrelated.count() == 1


@chroma
def test_invalid_provider_never_writes(tmp_path: Path) -> None:
    write(tmp_path, "A", "sample")
    provider = BatchProvider(Fake())
    (row,) = provider.embed_documents(chunk_documents(tmp_path))
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(tmp_path, provider)
        original = store.records()
        for change in (
            {"vector": (0.0,)},
            {"vector": (float("nan"), 1.0)},
            {"vector": (True, 0.0)},
            {"vector": (0.0, 0.0)},
            {"chunk_id": "0" * 64},
            {"fragment_id": "0" * 64},
            {"start": 1},
            {"sequence": 1},
            {"headings": ("other",)},
        ):
            with (
                patch.object(
                    provider, "embed_documents", return_value=(row.model_copy(update=change),)
                ),
                pytest.raises(StoreError),
            ):
                store.index(tmp_path, provider)
        with (
            patch.object(provider, "embed_documents", return_value=(row, row)),
            pytest.raises(StoreError),
        ):
            store.index(tmp_path, provider)
        (tmp_path / "A.md").write_text("broken")
        with pytest.raises(StoreError):
            store.rebuild(tmp_path, provider, confirm=True)
        assert store.records() == original


@chroma
@pytest.mark.parametrize(
    "meta",
    [{"owner": "other"}, {"profile": "invalid"}, {"fingerprint": "unknown"}, {"state": "other"}],
)
def test_bad_identity(tmp_path: Path, meta: dict) -> None:
    with ChromaStore(tmp_path, Fake.profile) as store:
        collection = store._collection()
        collection.modify(metadata=collection.metadata | meta)
        with pytest.raises(StoreError, match="incompatible_collection"):
            store.rebuild(ROOT, BatchProvider(Fake()), confirm=True)
    with pytest.raises(StoreError, match="incompatible_collection"):
        ChromaStore(tmp_path, Fake.profile)


@chroma
def test_missing_metadata_and_corruption(tmp_path: Path) -> None:
    write(tmp_path, "A", "hello")
    with ChromaStore(tmp_path, Fake.profile) as store:
        store.index(tmp_path, BatchProvider(Fake()))
        key = next(iter(store.records()))
        collection = store._collection()
        collection.update(ids=[key], embeddings=[[1.0, 0.0]])
        with pytest.raises(StoreError, match="invalid_manifest"):
            store.records()
        collection.modify(metadata={"unknown": "true"})
        with pytest.raises(StoreError, match="incompatible_collection"):
            store.inspect()

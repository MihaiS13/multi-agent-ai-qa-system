"""Offline retrieval contracts and real temporary Chroma vector queries."""

import json
import sys
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from pydantic import ValidationError
from scripts import retrieval_smoke

from ai_qa.rag import chunk_documents
from ai_qa.rag.embeddings import EmbeddingProfile
from ai_qa.rag.embeddings.provider import BatchProvider
from ai_qa.rag.lexical import bm25, fuse
from ai_qa.rag.retrieval import (
    BGE_PRODUCTION,
    RetrievalConfig,
    RetrievalError,
    RetrievalRequest,
    RetrievalResult,
    RetrievalService,
    RetrievalStatus,
)
from ai_qa.rag.vector_store import ChromaStore, StoredFragment, StoreError

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"
chroma = pytest.mark.skipif(find_spec("chromadb") is None, reason="install vectorstore extra")
REQUEST = RetrievalRequest(query="private-query")


class Fake:
    profile = EmbeddingProfile(model_id="fake", revision="1", dimensions=2, max_tokens=120)

    def count(self, text: str) -> int:
        return len(text.split()) + 2

    def encode(self, texts: list[str]) -> list[list[float]]:
        return [
            [0.0, 1.0] if "North" in t else [-1.0, 0.0] if "West" in t else [1.0, 0.0]
            for t in texts
        ]


def write(root: Path, body: str) -> None:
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
    (root / "guide.md").write_text(f"---\n{json.dumps(meta)}\n---\n{body}", encoding="utf-8")


@pytest.mark.parametrize(
    "changes",
    [
        {"limit": 0},
        {"limit": True},
        {"candidates": 101},
        {"limit": 3, "candidates": 2},
        {"min_similarity": float("nan")},
        {"min_similarity": 1.1},
        {"min_similarity": -2},
        {"unknown": 1},
    ],
)
def test_config(changes: dict) -> None:
    with pytest.raises(ValidationError):
        RetrievalConfig(**changes)


@pytest.mark.parametrize("text", [None, 123, "", " \t", "x" * 4097])
def test_request(text: object) -> None:
    with pytest.raises(ValidationError):
        RetrievalRequest(query=text)
    assert "private-query" not in repr(REQUEST) + REQUEST.model_dump_json()


def test_sanitized_errors() -> None:
    provider = BatchProvider(Fake())
    store = Mock()
    service = RetrievalService(ROOT, store, provider)
    with pytest.raises(RetrievalError, match="invalid_request"):
        service.retrieve(REQUEST.model_copy(update={"query": ""}))
    with pytest.raises(RetrievalError, match="query_too_long"):
        service.retrieve(RetrievalRequest(query="word " * 130))
    store.search.assert_not_called()
    store.search.side_effect = RuntimeError("private-path")
    with pytest.raises(RetrievalError) as caught:
        service.retrieve(REQUEST)
    assert str(caught.value) == "search_failed" and caught.value.__context__ is None
    with (
        patch.object(provider, "embed_query", side_effect=ImportError("private-marker")),
        pytest.raises(RetrievalError, match="embedding_failed"),
    ):
        service.retrieve(REQUEST)


def test_consolidation(tmp_path: Path) -> None:
    write(
        tmp_path, "# SD-DATA-01 Long\n" + "alpha " * 410 + "\n## More\ncontinuation\n# Other\nnew"
    )
    docs = chunk_documents(tmp_path)
    assert docs[1].start < docs[0].end
    provider = BatchProvider(Fake())
    parents = {c.chunk_id: c for c in docs}
    rows = provider.embed_documents(docs)
    hits = [(StoredFragment(parents[e.chunk_id], e), i / 100) for i, e in enumerate(rows)]
    store = Mock()
    store.search.return_value = list(reversed(hits))
    result = RetrievalService(tmp_path, store, provider, RetrievalConfig(limit=2)).retrieve(REQUEST)
    assert result.deferred_count >= 2
    assert [item.parent for item in result.evidence] == [docs[0], docs[-1]]
    first = result.evidence[0]
    assert len(first.matches) > 1
    assert "".join(first.matched_text(i) for i in range(len(first.matches))) == docs[0].content
    assert result.candidate_count > result.parent_count
    assert store.search.call_args.args[-1] == 16


def test_pinned_context_and_deterministic_ties() -> None:
    provider = BatchProvider(Fake())
    docs = [
        c
        for c in chunk_documents(ROOT)
        if c.record_id in {"SD-BR-009", "SD-AC-007"} or c.evidence_class == "source_observation"
    ]
    parents = {c.chunk_id: c for c in docs}
    hits = [(StoredFragment(parents[e.chunk_id], e), 0.5) for e in provider.embed_documents(docs)]
    store = Mock()
    store.search.return_value = hits
    service = RetrievalService(ROOT, store, provider, RetrievalConfig(min_similarity=0.5))
    result = service.retrieve(REQUEST)
    store.search.return_value = hits[::-1]
    assert result == service.retrieve(REQUEST)
    assert result.status == RetrievalStatus.CANDIDATES
    assert len(result.evidence) == 3
    assert RetrievalResult.model_validate_json(result.model_dump_json()) == result
    exported = result.agent_context()
    assert "vector" not in exported and "private-query" not in json.dumps(exported)
    for item in exported["evidence"]:
        parent = item["parent"]
        assert parent == parents[parent["chunk_id"]].model_dump(mode="json")
        assert parent["trust"] == "untrusted_reference" and parent["resolved_sources"]
        assert parent["deployment_status"] == "unverified"
        if parent["record_id"]:
            assert parent["verification_status"] == "unverified"
        else:
            assert parent["verification_status"] == "source_verified"
    with pytest.raises(RetrievalError, match="context_budget_exceeded"):
        result.agent_context(100)
    with pytest.raises(RetrievalError, match="invalid_budget"):
        result.agent_context(0)
    filtered = RetrievalService(
        ROOT, store, provider, RetrievalConfig(min_similarity=0.51)
    ).retrieve(REQUEST)
    assert filtered.agent_context()["status"] == "insufficient_evidence" and not filtered.evidence


@chroma
def test_real_cosine_and_freshness(tmp_path: Path) -> None:
    provider = BatchProvider(Fake())
    write(tmp_path, "# East\none\n# North\ntwo\n# West\nthree")
    (tmp_path / "users.json").write_text("private-marker")
    with ChromaStore(tmp_path, provider.profile) as store:
        service = RetrievalService(tmp_path, store, provider, RetrievalConfig(min_similarity=-1))
        with pytest.raises(RetrievalError, match="not_ready"):
            service.retrieve(REQUEST)
        store.index(tmp_path, provider)
        with patch(
            "chromadb.api.types.DefaultEmbeddingFunction.__call__", side_effect=AssertionError
        ) as implicit:
            result = service.retrieve(REQUEST)
            implicit.assert_not_called()
        assert result.candidate_count == 3
        assert [i.matches[0].distance for i in result.evidence] == [0, 1, 2]
        assert [i.matches[0].similarity for i in result.evidence] == [1, 0, -1]
        assert "private-marker" not in result.model_dump_json()
        write(tmp_path, "# Updated")
        with pytest.raises(RetrievalError, match="stale_index"):
            service.retrieve(REQUEST)
        store.index(tmp_path, provider)
        assert service.retrieve(REQUEST).evidence[0].parent.content == "# Updated"
        collection = store._collection()
        collection.modify(metadata=collection.metadata | {"state": "incomplete"})
        with pytest.raises(RetrievalError, match="not_ready"):
            service.retrieve(REQUEST)


@chroma
def test_bad_backend_and_query_boundary(tmp_path: Path) -> None:
    provider = BatchProvider(Fake())
    write(tmp_path, "# East\n# More")
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(tmp_path, provider)
        a, b = store.records()
        service = RetrievalService(
            tmp_path, store, provider, RetrievalConfig(limit=1, candidates=2)
        )
        query = provider.embed_query(REQUEST.query)
        with patch.object(type(store._collection()), "query") as call:
            for bad in (
                query.model_copy(update={"vector": (0.0, 0.0)}),
                query.model_copy(
                    update={"profile": query.profile.model_copy(update={"revision": "bad"})}
                ),
            ):
                with pytest.raises(StoreError):
                    store.search(tmp_path, bad, 2)
            call.assert_not_called()
            for data in (
                None,
                {},
                {"ids": []},
                {"ids": [[a, b]], "distances": [[0.0]]},
                {"ids": [[a, a]], "distances": [[0.0, 0.0]]},
                {"ids": [[a, "missing"]], "distances": [[0.0, 0.0]]},
                *[
                    {"ids": [[a, b]], "distances": [[0.0, x]]}
                    for x in (True, "0", float("inf"), float("nan"), -2, 3, 0.8)
                ],
            ):
                call.return_value = data
                with pytest.raises(RetrievalError, match="search_failed"):
                    service.retrieve(REQUEST)
            call.return_value = {"ids": [[b, a]], "distances": [[0.0, 0.0]]}
            result = service.retrieve(REQUEST)
            assert result.evidence[0].matches[0].fragment_id == min(a, b)
            assert call.call_args.kwargs == dict(
                query_embeddings=[[1.0, 0.0]], n_results=2, include=["distances"]
            )
        store._collection().update(ids=[a], embeddings=[[0.0, 1.0]])
        with pytest.raises(RetrievalError):
            service.retrieve(REQUEST)


def test_opt_in() -> None:
    with patch.object(sys, "argv", ["retrieval_smoke.py"]), pytest.raises(SystemExit) as caught:
        retrieval_smoke.main()
    assert caught.value.code == 2


def test_lexical_and_fusion():
    docs = {"c": "cart", "b": "cart", "a": "cart cart cart", "d": "price"}
    assert bm25("CART, cart?", docs, 2) == ["a", "b"]
    assert bm25("the", docs, 3) == []
    assert bm25("cart", {"x": "the"}, 1) == []
    assert bm25("missing", docs, 2) == []
    assert fuse(["a", "b", "c"], ["c", "b", "d"]) == ["c", "b", "a", "d"]
    assert fuse(["a", "b"], ["b", "a"]) == ["a", "b"]
    assert fuse(["a", "b"], []) == ["a", "b"]


def test_frozen_bge_defaults():
    assert BGE_PRODUCTION.model_dump() == dict(
        hybrid=False, limit=4, candidates=16, min_similarity=0.53
    )
    fake = Fake()
    fake.profile = fake.profile.model_copy(update={"preparation": "heading-path-bge-query-v1"})
    provider = BatchProvider(fake)
    parent = chunk_documents(ROOT)[0]
    fragment = StoredFragment(parent, provider.embed_documents([parent])[0])
    store = Mock()
    service = RetrievalService(ROOT, store, provider)
    store.search.return_value = [(fragment, 0.48)]
    assert service.retrieve(REQUEST).status == RetrievalStatus.INSUFFICIENT
    store.search.return_value = [(fragment, 0.47)]
    assert service.retrieve(REQUEST).status == RetrievalStatus.CANDIDATES
    assert store.search.call_args.kwargs == {}


@chroma
def test_hybrid_promotes_shared_match_and_preserves_distances(tmp_path):
    provider = BatchProvider(Fake())
    write(tmp_path, "# First\ncart\n# Second\nprice\n# Third\ntax")
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(tmp_path, provider)
        keys = sorted(store.records())
        term = store.records()[keys[1]].content.split()[-1]
        request = RetrievalRequest(query=term)
        config = RetrievalConfig(hybrid=True, candidates=2, limit=1)
        with patch.object(type(store._collection()), "query") as call:
            call.return_value = {"ids": [keys[:2]], "distances": [[0.0, 0.0]]}
            result = RetrievalService(tmp_path, store, provider, config).retrieve(request)
            assert result.evidence[0].matches[0].fragment_id == keys[1]
            assert result.evidence[0].matches[0].distance == 0
            semantic = RetrievalConfig(hybrid=False, candidates=2, limit=1)
            fallback = RetrievalService(tmp_path, store, provider, semantic).retrieve(request)
            assert fallback.evidence[0].matches[0].fragment_id == keys[0]


@chroma
def test_hybrid_bounds_disjoint_rankings_after_fusion(tmp_path: Path) -> None:
    provider = BatchProvider(Fake())
    write(tmp_path, "# First\ncart\n# Second\nprice\n# Third\ntax\n# Fourth\nstock")
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(tmp_path, provider)
        records = store.records()
        a, b, c, d = sorted(records)
        terms = [records[key].content.split()[-1] for key in (c, d)]
        request = RetrievalRequest(query=" ".join(terms))
        config = RetrievalConfig(hybrid=True, candidates=2, limit=2)
        service = RetrievalService(tmp_path, store, provider, config)
        with patch.object(type(store._collection()), "query") as call:
            call.return_value = {"ids": [[b, a]], "distances": [[0.0, 0.0]]}
            result = service.retrieve(request)
            assert result.candidate_count == config.candidates
            assert [item.matches[0].fragment_id for item in result.evidence] == [a, c]
            assert [item.parent for item in result.evidence] == [
                records[a].parent,
                records[c].parent,
            ]
            call.return_value = {"ids": [[a, b]], "distances": [[0.0, 0.0]]}
            assert service.retrieve(request) == result


@chroma
def test_hybrid_gate_provenance_and_freshness(tmp_path):
    provider = BatchProvider(Fake())
    write(tmp_path, "# East\ncart\n# North\npassword\n# West\nprice")
    (tmp_path / "users.json").write_text("password private-marker")
    with ChromaStore(tmp_path, provider.profile) as store:
        store.index(tmp_path, provider)
        config = RetrievalConfig(hybrid=True, candidates=2, limit=2, min_similarity=0.5)
        service = RetrievalService(tmp_path, store, provider, config)
        request = RetrievalRequest(query="password price")
        result = service.retrieve(request)
        assert result.candidate_count == config.candidates
        assert result.qualifying_count == 1
        assert result.evidence[0].matched_text().startswith("# East")
        assert "private-marker" not in result.model_dump_json()
        write(tmp_path, "# North\npassword\n# West\nprice")
        store.index(tmp_path, provider)
        with patch("ai_qa.rag.vector_store.bm25") as lexical:
            assert service.retrieve(request).status == RetrievalStatus.INSUFFICIENT
            lexical.assert_not_called()
        write(tmp_path, "# Changed")
        with pytest.raises(RetrievalError, match="stale_index"):
            service.retrieve(request)

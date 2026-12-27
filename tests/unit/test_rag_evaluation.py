"""Offline checks for the frozen retrieval benchmark."""

import json
import sys
from math import log2
from unittest.mock import Mock, patch

import pytest
from evaluation.rag import dataset, evaluate
from evaluation.rag.metrics import aggregate, ranking, summarize
from pydantic import ValidationError

from ai_qa.rag import chunk_documents, load_documents
from ai_qa.rag.embeddings import EmbeddingProfile
from ai_qa.rag.embeddings.provider import BatchProvider
from ai_qa.rag.retrieval import RetrievalError, RetrievalRequest, RetrievalService
from ai_qa.rag.vector_store import StoredFragment


@pytest.fixture(scope="module")
def corpus():
    chunks = chunk_documents(evaluate.ROOT)
    return chunks, dataset.load_cases(chunks)


def test_frozen(corpus):
    _, cases = corpus
    assert len(cases) == 100
    assert sum(c.split == "development" for c in cases) == 70
    assert dataset.fingerprint(cases) == dataset.PIN
    assert dataset.fingerprint(cases[::-1]) != dataset.PIN


def test_review_revision(corpus):
    previous = dataset.DATA.with_name("v1.jsonl").read_bytes().splitlines()
    current = dataset.DATA.read_bytes().splitlines()
    changes = [json.loads(b)["id"] for a, b in zip(previous, current, strict=True) if a != b]
    assert changes == ["RAG-044"]
    case = next(c for c in corpus[1] if c.id == "RAG-044")
    assert case.split == "development"
    assert case.groups == [["SD-FS-013", "SD-AC-024"]]
    for key in case.groups[0]:
        scores = ranking(case, [key], 4)
        assert scores["complete"] == 1
        assert scores["recall"] == 0.5


def test_conditional_denominators(corpus):
    case = corpus[1][0]
    rows = [
        dict(
            category=case.category,
            difficulty=case.difficulty,
            type=case.type,
            expected=case.expected,
            ms=1,
            issues=[],
            citations=0,
            correct=0,
            preserved=0,
            status=status,
            metrics=ranking(case, keys, 4),
        )
        for status, keys in [
            ("candidates", ["SD-AC-001"]),
            ("insufficient_evidence", []),
            ("error", []),
        ]
    ]
    stats = summarize(rows)
    for group in (
        stats["overall"],
        stats["category"][case.category],
        stats["difficulty"][case.difficulty],
    ):
        assert group["n"] == 3
        assert group["successful"] == group["ranked"] == 2
        assert group["hit"] == 0.5
        assert group["failure_rate"] == 1 / 3


@pytest.mark.parametrize(
    "scores,stage", [([], "outside_candidates"), ([0.34], "filtered"), ([0.35], "outside_final")]
)
def test_missing_stage(corpus, scores, stage):
    case = corpus[1][0]
    neighbors = [dict(key="SD-AC-001", similarity=s) for s in scores]
    keys = ["SD-DOC-OV#Purpose and audience"]
    flags = evaluate.classify(case, keys, neighbors, ranking(case, keys, 4), 0.35)
    assert set(flags) == {stage, "mostly_unjudged", "generic_first"}


def test_local_report_selection(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluate, "OUTPUT", tmp_path)
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setattr(sys, "argv", ["evaluate", "--local", "--category", "sorting", "--k", "3"])
    with (
        patch.object(evaluate, "SentenceTransformerProvider") as provider,
        patch.object(evaluate, "ChromaStore") as store,
        patch.object(evaluate, "version", return_value="mock"),
        patch.object(RetrievalService, "retrieve", side_effect=RetrievalError("private")),
    ):
        provider.return_value.profile.model_dump.return_value = {}
        store.return_value.__enter__.return_value.index.return_value.count = 113
        assert evaluate.main() == 1
    path = tmp_path / "v1.1" / "minilm" / "0.35" / "development-sorting-3.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["runs"]["3"]["summary"]["overall"]["n"] == 6
    assert "private" not in path.with_suffix(".md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "change",
    [
        {"split": "test"},
        {"query": " "},
        {"expected": "abstain"},
        {"groups": []},
        {"grades": {"X": 3}},
        {"groups": [["X"]]},
        {"type": "multi"},
        {"unexpected": True},
    ],
)
def test_bad_annotation(corpus, change):
    with pytest.raises(ValidationError):
        dataset.Case.model_validate(corpus[1][0].model_dump() | change)


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"id": "RAG-001"}, "duplicate"),
        ({"query": " !!! "}, "duplicate"),
        ({"confusable": ["SD-AC-999"]}, "unknown"),
        ({"confusable": ["SD-DOC-NONE#Heading"]}, "unknown"),
        ({"split": "held_out", "family": "standard"}, "leakage"),
        ({"query": "password: placeholder"}, "credential"),
    ],
)
def test_integrity(corpus, change, reason):
    chunks, cases = corpus
    other = dataset.Case.model_validate(cases[1].model_dump() | change)
    with pytest.raises(ValueError, match=reason):
        dataset.validate([cases[0], other], chunks)
    with pytest.raises(ValueError, match="duplicate"):
        dataset.validate(
            [cases[0], other.model_copy(update={"query": cases[0].query.upper()})], chunks
        )


def test_manual_grades(corpus):
    case = dataset.Case.model_validate(
        corpus[1][0].model_dump()
        | dict(type="multi", grades={"A": 2, "B": 2, "C": 1}, groups=[["A"], ["B"]])
    )
    assert ranking(case, ["C", "A", "A", "X", "B"], 4) == pytest.approx(
        dict(
            precision=0.25,
            recall=0.5,
            hit=1,
            rr=0.5,
            coverage=0.5,
            complete=0,
            ndcg=(1 + 3 / log2(3)) / (3 + 3 / log2(3) + 0.5),
        )
    )
    assert ranking(case, ["A", "B"], 4)["precision"] == 0.5
    assert ranking(case, ["A", "B"], 4)["complete"] == 1
    assert not any(ranking(case, [], 4).values())
    assert ranking(case, ["C"], 1)["ndcg"] == pytest.approx(1 / 3)


def test_abstention_and_latency():
    rows = [
        dict(
            ms=i,
            expected="abstain" if i <= 4 else "retrieve",
            status="error"
            if i == 4
            else "insufficient_evidence"
            if i in (1, 2, 5)
            else "candidates",
            issues=[],
            metrics={},
            citations=0,
            correct=0,
            preserved=0,
        )
        for i in range(1, 21)
    ]
    m = aggregate(rows)
    assert m["abstention"] == dict(
        tp=2, predicted=3, expected=3, eligible=19, precision=2 / 3, recall=2 / 3, accuracy=17 / 19
    )
    assert m["latency_ms"] == dict(mean=10.5, median=10.5, p95=19, maximum=20)
    assert m["failure_rate"] == 0.05
    assert m["citation_accuracy"] is None


def test_error_and_reports(corpus):
    cases = corpus[1]
    with patch.object(RetrievalService, "retrieve", side_effect=RetrievalError("private")) as call:
        runs = evaluate.evaluate([cases[0], cases[63]], [5], Mock(), Mock(), {})
    assert call.call_count == 2
    summary = runs["5"]["summary"]
    assert summary["overall"]["abstention"]["accuracy"] is None
    assert summary["overall"]["ranked"] == 0
    assert "hit" not in summary["category"]["authentication"]
    assert summary["category"]["unsupported"]["failure_rate"] == 1
    report = json.loads(json.dumps(dict(split="development", runs=runs), allow_nan=False))
    output = evaluate.markdown(report)
    assert "private" not in output
    assert "RAG-001 error" in output and "category/authentication" in output


def test_audit_and_trace(corpus):
    chunks, cases = corpus
    parent = next(c for c in chunks if c.record_id == "SD-AC-001")
    fake = Mock(
        profile=EmbeddingProfile(model_id="fake", revision="1", dimensions=2, max_tokens=512)
    )
    fake.count.return_value = 15
    fake.encode.return_value = [[1.0, 0.0]]
    provider = BatchProvider(fake)
    embedding = provider.embed_documents([parent])[0]
    store = Mock()
    row = StoredFragment(parent, embedding)
    store.records.return_value = {embedding.fragment_id: row}
    store.search.return_value = [(row, 0.2)]
    parents = {parent.chunk_id: parent}
    runs = evaluate.evaluate(cases[:1], [1, 4, 5], provider, store, parents)
    assert store.search.call_count == 2
    assert runs["1"]["summary"]["overall"]["precision"] == 1
    assert runs["4"]["summary"]["overall"]["citation_accuracy"] == 1
    assert runs["5"]["summary"]["overall"]["provenance_accuracy"] == 1
    result = RetrievalService(evaluate.ROOT, store, provider).retrieve(
        RetrievalRequest(query="test")
    )
    bodies = {d.source_path: d.content for d in load_documents(evaluate.ROOT)}
    assert not evaluate.audit(result, parents, store.records(), {})[0]["valid"]
    item = result.evidence[0]
    changed = parent.model_copy(update={"deployment_status": "verified"})
    altered = result.model_copy(update={"evidence": (item.model_copy(update={"parent": changed}),)})
    assert not evaluate.audit(altered, parents, store.records(), bodies)[0]["preserved"]


@pytest.mark.parametrize(
    "args",
    [
        [],
        ["--loc"],
        ["--held-out"],
        ["--local", "--held-out", "--hybrid"],
        ["--local", "--held-out", "--threshold", "0.55"],
        ["--local", "--held-out", "--k", "5"],
    ],
)
def test_opt_in(args):
    with (
        patch.object(sys, "argv", ["evaluate", *args]),
        patch.object(evaluate, "chunk_documents") as read,
    ):
        with pytest.raises(SystemExit) as exc:
            evaluate.main()
        assert exc.value.code == 2
        read.assert_not_called()

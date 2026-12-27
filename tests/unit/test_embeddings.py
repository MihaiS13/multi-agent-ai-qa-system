"""Deterministic embedding boundary tests. No ML installation or model cache required."""

import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError
from scripts import embedding_smoke

from ai_qa.rag import DocumentChunk, chunk_documents
from ai_qa.rag.embeddings import (
    DocumentEmbedding,
    EmbeddingConfig,
    EmbeddingError,
    EmbeddingInputTooLongError,
    EmbeddingProfile,
    SentenceTransformerProvider,
    snapshot,
)
from ai_qa.rag.embeddings.provider import BatchProvider

ROOT = Path(__file__).resolve().parents[2] / "knowledge_base"


class Fake:
    profile = EmbeddingProfile(model_id="fake", revision="1", dimensions=2, max_tokens=64)

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    def count(self, text: str) -> int:
        return len(text) + 2

    def encode(self, texts: list[str]) -> list[list[float]]:
        self.batches.append(texts)
        return [[1.0, 0.0] if len(t) % 2 else [0.0, 1.0] for t in texts]


def chunk(text: str, **extra: object) -> DocumentChunk:
    data = chunk_documents(ROOT)[0].model_dump()
    data.update(content=text, start=20, end=20 + len(text), headings=())
    return DocumentChunk.model_validate(data | extra)


@pytest.mark.parametrize("value", [0, -1, True, "2", 1.5])
def test_config(value: object) -> None:
    with pytest.raises(ValidationError):
        EmbeddingConfig(batch_size=value)


def test_profile() -> None:
    provider = BatchProvider(Fake(), EmbeddingConfig(batch_size=1))
    assert provider.profile.fingerprint == BatchProvider(Fake()).profile.fingerprint
    assert (
        provider.profile.fingerprint
        != provider.profile.model_copy(update={"revision": "2"}).fingerprint
    )
    provider._backend.profile = provider.profile.model_copy(update={"dimensions": 3})
    with pytest.raises(EmbeddingError, match="profile_mismatch"):
        provider.embed_query("valid")


def test_corpus_order_and_associations() -> None:
    fake = Fake()
    provider = BatchProvider(fake)
    docs = chunk_documents(ROOT)
    rows = provider.embed_documents(docs)
    assert rows == BatchProvider(Fake(), EmbeddingConfig(batch_size=7)).embed_documents(docs)
    assert len({r.fragment_id for r in rows}) == len(rows) > 108
    assert all(len(batch) == 16 for batch in fake.batches[:-1])
    inputs = [t for batch in fake.batches for t in batch]
    assert list(dict.fromkeys(r.chunk_id for r in rows)) == [c.chunk_id for c in docs]
    for c in docs:
        cursor = c.start
        for seq, r in enumerate(r for r in rows if r.chunk_id == c.chunk_id):
            assert r.sequence == seq and cursor == r.start < r.end
            assert r.headings == c.headings and r.record_id == c.record_id
            cursor = r.end
        assert cursor == c.end
    for r, text in zip(rows, inputs, strict=True):
        assert r.token_count == fake.count(text) <= 64
        assert r.vector == ((1.0, 0.0) if len(text) % 2 else (0.0, 1.0))
    assert DocumentEmbedding.model_validate_json(rows[0].model_dump_json()) == rows[0]


def test_allowlist_and_heading_context() -> None:
    fake = Fake()
    c = chunk(
        "## SD-AC-001 Example\nbody",
        headings=("Guide", "SD-AC-001 Example"),
        record_id="SD-AC-001",
        source_refs=["private-marker"],
    )
    BatchProvider(fake).embed_documents([c])
    assert fake.batches == [["Guide\n" + c.content]]
    with pytest.raises(EmbeddingError):
        BatchProvider(fake).embed_documents([c.model_copy(update={"source_path": "users.json"})])
    with pytest.raises(EmbeddingError):
        BatchProvider(fake).embed_documents([c, c])
    with pytest.raises(EmbeddingError):
        BatchProvider(fake).embed_documents([c.model_copy(update={"content": ""})])


@pytest.mark.parametrize("value", [None, [], ["private-marker"], [{"password": "private-marker"}]])
def test_bad_input(value: object) -> None:
    with pytest.raises(EmbeddingError, match="invalid_chunks"):
        BatchProvider(Fake()).embed_documents(value)


def test_limits() -> None:
    fake = Fake()
    provider = BatchProvider(fake)
    assert provider.embed_query("a" * 62).vector == (0.0, 1.0)
    with pytest.raises(EmbeddingInputTooLongError):
        provider.embed_query("a" * 63)
    assert len(provider.embed_documents([chunk("a" * 62)])) == 1
    assert len(provider.embed_documents([chunk("a" * 63, headings=("b" * 300,))])) == 2
    with pytest.raises(EmbeddingInputTooLongError):
        provider.embed_documents([chunk("a" + " " * 100)])
    assert len(fake.batches) == 3


@pytest.mark.parametrize("query", [None, "", " ", "\n", 42, False, ["private-marker"]])
def test_bad_query(query: object) -> None:
    with pytest.raises(EmbeddingError, match="invalid_query"):
        BatchProvider(Fake()).embed_query(query)


@pytest.mark.parametrize(
    "rows",
    [
        [],
        None,
        [[1.0, 0.0], [1.0, 0.0]],
        [1.0, 0.0],
        [[]],
        [[1.0]],
        [[0.0, 0.0]],
        [[1.0, 1.0]],
        [[float("nan"), 0.0]],
        [[float("inf"), 1.0]],
        [[True, 0.0]],
        [["1", 0.0]],
        [[[1.0], 0.0]],
    ],
)
def test_bad_outputs(rows: object) -> None:
    fake = Fake()
    with patch.object(fake, "encode", return_value=rows), pytest.raises(EmbeddingError):
        BatchProvider(fake).embed_query("query")


@pytest.mark.parametrize("operation", ["count", "encode"])
def test_sanitized(operation: str) -> None:
    fake = Fake()
    with (
        patch.object(fake, operation, side_effect=RuntimeError("private-marker")),
        pytest.raises(EmbeddingError) as caught,
    ):
        BatchProvider(fake).embed_query("private-query")
    assert "private" not in repr(caught.value)
    assert caught.value.__context__ is None


def test_missing_dependencies() -> None:
    with (
        patch("ai_qa.rag.embeddings.local.verify"),
        patch.dict(sys.modules, {"sentence_transformers": None}),
        pytest.raises(EmbeddingError, match="missing_dependencies"),
    ):
        SentenceTransformerProvider()


def test_bge_query_budget_and_document_preparation():
    fake = Fake()
    fake.profile = fake.profile.model_copy(update={"preparation": "heading-path-bge-query-v1"})
    provider = BatchProvider(fake)
    provider.embed_query("cart")
    assert fake.batches[0] == ["Represent this sentence for searching relevant passages: cart"]
    with pytest.raises(EmbeddingInputTooLongError):
        provider.embed_query("x" * 20)
    with pytest.raises(EmbeddingError, match="invalid_query"):
        provider.embed_query(" ")
    provider.embed_documents([chunk("cart")])
    assert fake.batches[-1] == ["cart"]


def test_bge_snapshot_separate(tmp_path):
    (tmp_path / "model.safetensors").write_bytes(b"bad")
    with (
        patch.object(snapshot, "BGE_FILES", {"model.safetensors": sha256(b"ok").hexdigest()}),
        pytest.raises(ValueError, match="snapshot_hash"),
    ):
        snapshot.verify(tmp_path, bge=True)


def test_missing_snapshot(tmp_path: Path) -> None:
    with (
        patch("ai_qa.rag.embeddings.local.SNAPSHOT", tmp_path),
        pytest.raises(EmbeddingError, match="model_unavailable") as caught,
    ):
        SentenceTransformerProvider()
    assert caught.value.__context__ is None


def test_snapshot_integrity(tmp_path: Path) -> None:
    with patch.object(snapshot, "FILES", {"file": "invalid"}):
        (tmp_path / "file").write_bytes(b"tamper")
        with pytest.raises(ValueError, match="snapshot_hash"):
            snapshot.verify(tmp_path)


@pytest.mark.parametrize("valid", [True, False])
def test_staged_provisioning(tmp_path: Path, valid: bool) -> None:
    target = tmp_path / "model"
    with (
        patch.object(snapshot, "SNAPSHOT", target),
        patch.object(snapshot, "FILES", {"file": sha256(b"ok").hexdigest()}),
        patch.object(
            snapshot, "urlopen", return_value=BytesIO(b"ok" if valid else b"bad")
        ) as fetch,
    ):
        if valid:
            snapshot.provision()
            snapshot.provision()
            assert (target / "file").read_bytes() == b"ok"
        else:
            with pytest.raises(ValueError):
                snapshot.provision()
            assert not list(tmp_path.iterdir())
        fetch.assert_called_once()
        assert snapshot.REVISION in fetch.call_args.args[0]


def test_mocked_local_adapter() -> None:
    module = MagicMock()
    model = module.SentenceTransformer.return_value
    model.get_embedding_dimension.return_value = 384
    model.max_seq_length = 256
    model.device.type = "cpu"
    ids = MagicMock()
    ids.__getitem__.return_value.tolist.return_value = [1, 2, 3]
    model.preprocess.return_value = {"input_ids": [ids], "attention_mask": [MagicMock()]}
    model.tokenizer.side_effect = lambda text, **kwargs: {
        "input_ids": [1, 2, 3] if isinstance(text, str) else [[1, 2, 3]]
    }
    model.encode.return_value.dtype = "float32"
    model.encode.return_value.tolist.return_value = [[1.0] + [0.0] * 383]
    with (
        patch("ai_qa.rag.embeddings.local.verify"),
        patch.dict(sys.modules, {"sentence_transformers": module}),
    ):
        provider = SentenceTransformerProvider()
        assert provider.embed_query("test").vector[0] == 1.0
        options = module.SentenceTransformer.call_args.kwargs
        assert options["local_files_only"] and not options["trust_remote_code"]
        assert options["device"] == "cpu" and options["model_kwargs"]["use_safetensors"]
        model.encode.return_value.dtype = "float16"
        with pytest.raises(EmbeddingError):
            provider.embed_query("test")
        ids.__getitem__.return_value.tolist.return_value = [1, 2]
        with pytest.raises(EmbeddingError):
            provider.embed_query("test")
        model.max_seq_length = 512
        with pytest.raises(EmbeddingError):
            SentenceTransformerProvider()


def test_smoke_requires_opt_in() -> None:
    with patch.object(sys, "argv", ["embedding_smoke.py"]), pytest.raises(SystemExit) as caught:
        embedding_smoke.main()
    assert caught.value.code == 2


def test_smoke_offline(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    class SmokeFake(Fake):
        profile = EmbeddingProfile(model_id="offline", revision="1", dimensions=384, max_tokens=256)

        def encode(self, texts: list[str]) -> list[list[float]]:
            return [[1.0] + [0.0] * 383 for _ in texts]

    monkeypatch.setattr(sys, "argv", ["embedding_smoke.py", "--local"])
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    monkeypatch.setattr(
        embedding_smoke, "SentenceTransformerProvider", lambda: BatchProvider(SmokeFake())
    )
    assert embedding_smoke.main() == 0
    monkeypatch.setattr(embedding_smoke, "chunk_documents", lambda root: [])
    assert embedding_smoke.main() == 1
    assert "Local smoke failed" in capsys.readouterr().out


def test_fragment_metadata_validation() -> None:
    c = chunk("continuation", record_id="SD-AC-001")
    fake = Fake()
    row = BatchProvider(fake).embed_documents([c])[0]
    assert fake.batches == [["SD-AC-001\ncontinuation"]]
    with pytest.raises(ValidationError):
        DocumentEmbedding.model_validate(row.model_dump() | {"end": row.start})

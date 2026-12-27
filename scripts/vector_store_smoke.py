"""Opt-in local persistence and provenance check in a fresh temporary database."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from ai_qa.rag import chunk_documents
from ai_qa.rag.embeddings import SentenceTransformerProvider
from ai_qa.rag.vector_store import ChromaStore, StoreError


def require(condition: bool) -> None:
    if not condition:
        raise RuntimeError("verification_failed")


def run(storage: Path) -> None:
    root = Path("knowledge_base")
    provider = SentenceTransformerProvider()
    profile = provider.profile
    parents = {c.chunk_id: c for c in chunk_documents(root)}
    with ChromaStore(storage, profile) as store:
        require(store.inspect().state == "empty")
        started = perf_counter()
        with patch(
            "chromadb.api.types.DefaultEmbeddingFunction.__call__", side_effect=AssertionError
        ) as implicit:
            require(store.index(root, provider).count == 113)
            require(not implicit.called)
        first = perf_counter() - started
        rows = store.records()
        require(len(rows) == 113 and {r.parent.chunk_id for r in rows.values()} == parents.keys())
        require(len(parents) == 108 and len({c.document_id for c in parents.values()}) == 8)
        records = {
            c.record_id
            for c in parents.values()
            if c.record_id and not c.record_id.startswith("SD-DATA-")
        }
        require(len(records) == 80)
        for key, r in rows.items():
            require(
                r.parent == parents[r.embedding.chunk_id] and r.parent.source_path.endswith(".md")
            )
            require(key == r.embedding.fragment_id and len(r.embedding.vector) == 384)
        started = perf_counter()
        with patch(
            "chromadb.api.types.DefaultEmbeddingFunction.__call__", side_effect=AssertionError
        ) as implicit:
            require(store.index(root, provider).count == 113)
            require(not implicit.called)
        repeat = perf_counter() - started
        require(store.records() == rows)
    started = perf_counter()
    with ChromaStore(storage, profile) as reopened:
        elapsed = perf_counter() - started
        require(reopened.records() == rows)
        reopened.check_query(provider.embed_query("Checkout requirements"))
    try:
        ChromaStore(storage, profile.model_copy(update={"revision": "mismatch"}))
    except StoreError as exc:
        require(str(exc) == "incompatible_collection")
    else:
        raise RuntimeError
    size = sum(p.stat().st_size for p in storage.rglob("*") if p.is_file())
    print(f"index={first:.3f}s repeat={repeat:.3f}s reopen={elapsed:.3f}s bytes={size}")
    print("8 Markdown documents, 108 parents, 113 unique vectors, 80 records")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", required=True)
    parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    original = Path.read_bytes

    def read(path: Path) -> bytes:
        if path.parent.name == "test_data":
            raise RuntimeError
        return original(path)

    try:
        with (
            TemporaryDirectory() as temp,
            patch("socket.socket.connect", side_effect=OSError) as connect,
            patch.object(Path, "read_bytes", read),
        ):
            run(Path(temp))
            require(not connect.called)
    except Exception as exc:
        print(f"Storage smoke failed ({type(exc).__name__})")
        return 1
    print("Storage smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

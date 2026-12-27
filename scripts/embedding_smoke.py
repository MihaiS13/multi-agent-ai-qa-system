"""Opt-in local numerical checks. Never downloads or indexes anything."""

import argparse
import math
import os
from statistics import median
from time import perf_counter
from unittest.mock import patch

from ai_qa.rag import chunk_documents
from ai_qa.rag.embeddings import EmbeddingError, SentenceTransformerProvider
from ai_qa.rag.embeddings.provider import _context


def require(condition: bool) -> None:
    if not condition:
        raise EmbeddingError("smoke_check_failed")


def run() -> None:
    chunks = chunk_documents("knowledge_base")
    started = perf_counter()
    provider = SentenceTransformerProvider()
    profile = provider.profile
    print(
        f"Verified {profile.model_id} {profile.revision} CPU load={perf_counter() - started:.3f}s",
        flush=True,
    )
    records = {
        c.record_id for c in chunks if c.record_id and not c.record_id.startswith("SD-DATA-")
    }
    require(len(chunks) == 108 and len(records) == 80)
    lengths = [provider._count(_context(c, c.content) + c.content) for c in chunks]
    print(
        f"chunks={len(chunks)} records={len(records)} "
        f"tokens={min(lengths)}/{median(lengths)}/{max(lengths)} "
        f"oversized={sum(n > profile.max_tokens for n in lengths)}"
    )
    started = perf_counter()
    rows = provider.embed_documents(chunks)
    print(
        f"fragments={len(rows)} max_tokens={max(r.token_count for r in rows)} "
        f"documents={perf_counter() - started:.3f}s",
        flush=True,
    )
    parts = [p for c in chunks for p in provider._parts(c)]
    require(len({r.fragment_id for r in rows}) == len(parts) == len(rows))
    cursor = {c.chunk_id: c.start for c in chunks}
    worst = 0.0
    started = perf_counter()
    for part, row in zip(parts, rows, strict=True):
        require(
            row.chunk_id == part.parent.chunk_id
            and cursor[row.chunk_id] == row.start
            and row.end == part.end
        )
        cursor[row.chunk_id] = row.end
        require(
            row.profile == profile
            and len(row.vector) == 384
            and row.token_count == provider._count(part.text) <= 256
        )
        # Compare each ordered batch row to independent single-input inference.
        single = provider.embed_query(part.text)
        worst = max(worst, max(abs(a - b) for a, b in zip(row.vector, single.vector, strict=True)))
    require(all(cursor[c.chunk_id] == c.end for c in chunks) and worst < 1e-4)
    print(f"single-row cross-check={perf_counter() - started:.3f}s max_delta={worst:.3g}")
    started = perf_counter()
    query = provider.embed_query("How does checkout handle missing required fields?")
    print(
        f"query={perf_counter() - started:.3f}s dimensions={len(query.vector)} "
        f"norm={math.hypot(*query.vector):.7f}"
    )
    repeat = provider.embed_query("How does checkout handle missing required fields?")
    require(math.dist(query.vector, repeat.vector) < 1e-4)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", required=True)
    parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        with patch("socket.socket.connect", side_effect=OSError) as connect:
            run()
            require(not connect.called)
    except Exception as exc:
        print(f"Local smoke failed ({type(exc).__name__})")
        return 1
    print("Local smoke passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

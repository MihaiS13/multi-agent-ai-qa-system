"""Token-aware preparation and atomic validation shared by embedding backends."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from hashlib import sha256
from typing import Protocol

from ..models import DocumentChunk
from .models import (
    DocumentEmbedding,
    EmbeddingConfig,
    EmbeddingError,
    EmbeddingInputTooLongError,
    EmbeddingProfile,
    QueryEmbedding,
)


def fragment_id(profile: EmbeddingProfile, chunk_id: str, start: int, end: int) -> str:
    """Share the exact fragment identity rule with persistence validation."""
    identity = f"{profile.fingerprint}:{chunk_id}:{start}:{end}"
    return sha256(identity.encode()).hexdigest()


class EmbeddingProvider(Protocol):
    @property
    def profile(self) -> EmbeddingProfile: ...
    def embed_documents(self, chunks: Sequence[DocumentChunk]) -> tuple[DocumentEmbedding, ...]: ...
    def embed_query(self, query: str) -> QueryEmbedding: ...


class Backend(Protocol):
    profile: EmbeddingProfile

    def count(self, text: str) -> int: ...
    def encode(self, texts: list[str]) -> list[list[float]]: ...


@dataclass(frozen=True)
class _Part:
    parent: DocumentChunk = field(repr=False)
    text: str = field(repr=False)
    start: int
    end: int
    tokens: int
    sequence: int


def _context(chunk: DocumentChunk, body: str) -> str:
    titles = list(chunk.headings)
    if titles and re.match(r"^\s*#{1,6}\s+" + re.escape(titles[-1]) + r"(?:\s|$)", body):
        titles.pop()
    if (
        chunk.record_id
        and not any(t.startswith(chunk.record_id) for t in titles)
        and not re.match(r"^\s*#{1,6}\s+" + re.escape(chunk.record_id) + r"(?:\s|$)", body)
    ):
        titles.append(chunk.record_id)
    return " > ".join(titles) + "\n" if titles else ""


def _split(text: str) -> int:
    """Prefer a balanced paragraph, line or word break. Keep both halves meaningful."""
    first = len(text) - len(text.lstrip()) + 1
    last = len(text.rstrip()) - 1
    if first > last:
        raise EmbeddingInputTooLongError("input_too_long")
    middle = max(first, min(last, len(text) // 2))
    for sep in ("\n\n", "\n", " "):
        choices = [
            m.end()
            for m in re.finditer(sep, text)
            if first <= m.end() <= last and abs(m.end() - middle) <= len(text) // 4
        ]
        if choices:
            return min(choices, key=lambda pos: abs(pos - middle))
    return middle


class BatchProvider:
    """A backend returns rows in request order. No partial results escape failures."""

    def __init__(self, backend: Backend, config: EmbeddingConfig | None = None) -> None:
        self._backend = backend
        self._profile = backend.profile
        self._config = (
            EmbeddingConfig()
            if config is None
            else EmbeddingConfig.model_validate(config.model_dump())
        )

    @property
    def profile(self) -> EmbeddingProfile:
        return self._profile

    def _count(self, text: str) -> int:
        try:
            count = self._backend.count(text)
            if type(count) is int and count > 0:
                return count
        except Exception:
            pass
        raise EmbeddingError("tokenization_failed")

    def _parts(self, chunk: DocumentChunk) -> Iterator[_Part]:
        pending = [(0, len(chunk.content))]
        sequence = 0
        while pending:
            start, end = pending.pop()
            body = chunk.content[start:end]
            context = _context(chunk, body)
            if context and self._count(context) > self.profile.max_tokens // 2:
                # The full hierarchy stays in metadata even for pathological headings.
                context = chunk.record_id + "\n" if chunk.record_id else ""
            text = context + body
            tokens = self._count(text)
            if tokens > self.profile.max_tokens:
                mid = start + _split(body)
                pending.extend([(mid, end), (start, mid)])
                continue
            yield _Part(chunk, text, chunk.start + start, chunk.start + end, tokens, sequence)
            sequence += 1

    def _batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        try:
            rows = self._backend.encode(texts.copy())
        except Exception:
            rows = None
        if rows is None:
            raise EmbeddingError("inference_failed")
        if self._backend.profile != self.profile:
            raise EmbeddingError("profile_mismatch")
        if type(rows) is not list or len(rows) != len(texts):
            raise EmbeddingError("invalid_batch")
        vectors = []
        for row in rows:
            if type(row) is not list or any(type(x) is not float for x in row):
                raise EmbeddingError("invalid_vector")
            try:
                vector = QueryEmbedding(profile=self.profile, vector=tuple(row))
            except ValueError:
                vector = None
            if vector is None:
                raise EmbeddingError("invalid_vector")
            vectors.append(vector.vector)
        return vectors

    def embed_query(self, query: str) -> QueryEmbedding:
        if type(query) is not str or not query.strip():
            raise EmbeddingError("invalid_query")
        if self.profile.preparation == "heading-path-bge-query-v1":
            query = "Represent this sentence for searching relevant passages: " + query
        if self._count(query) > self.profile.max_tokens:
            raise EmbeddingInputTooLongError("query_too_long")
        return QueryEmbedding(profile=self.profile, vector=self._batch([query])[0])

    def embed_documents(self, chunks: Sequence[DocumentChunk]) -> tuple[DocumentEmbedding, ...]:
        if (
            not isinstance(chunks, Sequence)
            or not chunks
            or any(type(c) is not DocumentChunk for c in chunks)
        ):
            raise EmbeddingError("invalid_chunks")
        try:
            chunks = tuple(
                DocumentChunk.model_validate(c.model_dump(warnings="error")) for c in chunks
            )
        except Exception:
            chunks = ()
        if not chunks or any(not c.source_path.lower().endswith(".md") for c in chunks):
            raise EmbeddingError("invalid_chunks")
        if len({c.chunk_id for c in chunks}) != len(chunks):
            raise EmbeddingError("duplicate_chunk")
        parts = [p for chunk in chunks for p in self._parts(chunk)]
        results = []
        size = self._config.batch_size
        for offset in range(0, len(parts), size):
            batch = parts[offset : offset + size]
            vectors = self._batch([p.text for p in batch])
            for part, vector in zip(batch, vectors, strict=True):
                c = part.parent
                results.append(
                    DocumentEmbedding(
                        profile=self.profile,
                        vector=vector,
                        chunk_id=c.chunk_id,
                        fragment_id=fragment_id(self.profile, c.chunk_id, part.start, part.end),
                        sequence=part.sequence,
                        start=part.start,
                        end=part.end,
                        headings=c.headings,
                        record_id=c.record_id,
                        token_count=part.tokens,
                    )
                )
        return tuple(results)

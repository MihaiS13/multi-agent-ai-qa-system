"""Bounded semantic and hybrid evidence for the future Knowledge Agent."""

from enum import StrEnum
from pathlib import Path
from typing import Protocol, Self

from pydantic import ConfigDict, Field, model_validator

from .embeddings import (
    EmbeddingInputTooLongError,
    EmbeddingProfile,
    EmbeddingProvider,
    QueryEmbedding,
)
from .embeddings.provider import fragment_id
from .models import DocumentChunk, _Contract
from .vector_store import StoredFragment, StoreError


class RetrievalError(Exception):
    """Sanitized operational failure, distinct from insufficient evidence."""


class RetrievalStatus(StrEnum):
    CANDIDATES = "candidates"
    INSUFFICIENT = "insufficient_evidence"


class RetrievalConfig(_Contract):
    model_config = ConfigDict(revalidate_instances="always")
    hybrid: bool = False
    limit: int = Field(default=4, ge=1, le=100)
    candidates: int = Field(default=16, ge=1, le=100)
    min_similarity: float = Field(default=0.35, ge=-1, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def check_limits(self) -> Self:
        if self.limit > self.candidates:
            raise ValueError("invalid_limits")
        return self


# Frozen on the v1.1 development split before the single held-out measurement.
BGE_PRODUCTION = RetrievalConfig(hybrid=False, limit=4, candidates=16, min_similarity=0.53)


class RetrievalRequest(_Contract):
    model_config = ConfigDict(revalidate_instances="always")
    query: str = Field(pattern=r"\S", max_length=4096, repr=False, exclude=True)


class SourceReference(_Contract):
    """Absolute matched span in the enclosing parent. No copied source text."""

    fragment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    sequence: int = Field(ge=0)
    start: int
    end: int
    distance: float = Field(ge=-1e-6, le=2.000001, allow_inf_nan=False)

    @property
    def similarity(self) -> float:
        return 1 - self.distance


class RetrievedEvidence(_Contract):
    parent: DocumentChunk
    matches: tuple[SourceReference, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_spans(self) -> Self:
        for ref in self.matches:
            if not self.parent.start <= ref.start < ref.end <= self.parent.end:
                raise ValueError("invalid_span")
        return self

    def matched_text(self, index: int = 0) -> str:
        match = self.matches[index]
        return self.parent.content[match.start - self.parent.start : match.end - self.parent.start]


class RetrievalResult(_Contract):
    status: RetrievalStatus
    profile: EmbeddingProfile
    evidence: tuple[RetrievedEvidence, ...]
    candidate_count: int
    qualifying_count: int
    parent_count: int
    deferred_count: int

    @model_validator(mode="after")
    def check_citations(self) -> Self:
        if bool(self.evidence) != (self.status == RetrievalStatus.CANDIDATES):
            raise ValueError("invalid_status")
        seen = set()
        for item in self.evidence:
            for ref in item.matches:
                expected = fragment_id(self.profile, item.parent.chunk_id, ref.start, ref.end)
                if ref.fragment_id != expected or expected in seen:
                    raise ValueError("invalid_citation")
                seen.add(expected)
        return self

    def agent_context(self, max_chars: int = 32000) -> dict:
        """Return whole evidence with all citations, or fail explicitly on overflow."""
        if type(max_chars) is not int or max_chars < 1:
            raise RetrievalError("invalid_budget")
        if len(self.model_dump_json()) > max_chars:
            raise RetrievalError("context_budget_exceeded")
        return self.model_dump(mode="json")


class SearchStore(Protocol):
    def search(
        self,
        root: str | Path,
        query: QueryEmbedding,
        limit: int,
        *,
        lexical_query: str | None = None,
        min_similarity: float = 0.35,
    ) -> list[tuple[StoredFragment, float]]: ...


def _related(a: DocumentChunk, b: DocumentChunk) -> bool:
    if a.document_id != b.document_id:
        return False
    return (a.record_id is not None and a.record_id == b.record_id) or (
        a.start < b.end and b.start < a.end
    )


def _rank(
    hits: list[tuple[StoredFragment, float]], config: RetrievalConfig, profile: EmbeddingProfile
) -> RetrievalResult:
    groups: dict[str, list[SourceReference]] = {}
    parents = {}
    if not config.hybrid:
        hits = sorted(hits, key=lambda hit: (hit[1], hit[0].embedding.fragment_id))
    for row, distance in hits:
        e = row.embedding
        ref = SourceReference(
            fragment_id=e.fragment_id,
            sequence=e.sequence,
            start=e.start,
            end=e.end,
            distance=distance,
        )
        if ref.similarity < config.min_similarity:
            continue
        parents[e.chunk_id] = row.parent
        groups.setdefault(e.chunk_id, []).append(ref)
    # First cover distinct records and spans, then fill remaining slots with
    # complementary context. Never splice parent text or combine provenance.
    primary = []
    deferred = []
    for key, matches in groups.items():
        item = RetrievedEvidence(parent=parents[key], matches=tuple(matches))
        target = (
            deferred if any(_related(item.parent, other.parent) for other in primary) else primary
        )
        target.append(item)
    return RetrievalResult(
        status=RetrievalStatus.CANDIDATES if primary else RetrievalStatus.INSUFFICIENT,
        profile=profile,
        evidence=tuple((primary + deferred)[: config.limit]),
        candidate_count=len(hits),
        qualifying_count=sum(map(len, groups.values())),
        parent_count=len(groups),
        deferred_count=len(deferred),
    )


class RetrievalService:
    def __init__(
        self,
        root: str | Path,
        store: SearchStore,
        provider: EmbeddingProvider,
        config: RetrievalConfig | None = None,
    ) -> None:
        self._root = root
        self._store = store
        self._provider = provider
        if config is None:
            config = (
                BGE_PRODUCTION
                if provider.profile.preparation == "heading-path-bge-query-v1"
                else RetrievalConfig()
            )
        self._config = RetrievalConfig.model_validate(config)

    def retrieve(self, request: RetrievalRequest) -> RetrievalResult:
        category = "invalid_request"
        try:
            request = RetrievalRequest.model_validate(request)
            category = "embedding_failed"
            query = self._provider.embed_query(request.query)
            if query.profile != self._provider.profile:
                raise ValueError
            category = "search_failed"
            if self._config.hybrid:
                hits = self._store.search(
                    self._root,
                    query,
                    self._config.candidates,
                    lexical_query=request.query,
                    min_similarity=self._config.min_similarity,
                )
            else:
                hits = self._store.search(self._root, query, self._config.candidates)
            return _rank(hits, self._config, query.profile)
        except EmbeddingInputTooLongError:
            category = "query_too_long"
        except StoreError as exc:
            if str(exc) in {
                "not_ready",
                "stale_index",
                "incompatible_profile",
                "incompatible_collection",
            }:
                category = str(exc)
        except Exception:
            pass
        raise RetrievalError(category)

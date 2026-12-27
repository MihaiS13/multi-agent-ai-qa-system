"""Single-process persistent Chroma index for one approved Markdown corpus."""

import json
import math
from collections.abc import Callable, Sequence
from contextlib import chdir
from dataclasses import dataclass
from functools import wraps
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from typing import Self

from .chunker import chunk_documents
from .embeddings import DocumentEmbedding, EmbeddingProfile, EmbeddingProvider, QueryEmbedding
from .embeddings.provider import fragment_id
from .lexical import bm25, fuse
from .models import DocumentChunk

_NAME = "ai-qa-saucedemo-v1"


def _distance(row: StoredFragment, query: QueryEmbedding) -> float:
    vector = row.embedding.vector
    return 1 - math.sumprod(vector, query.vector) / (
        math.hypot(*vector) * math.hypot(*query.vector)
    )


class StoreError(Exception):
    """Fixed diagnostic categories only."""


def _guard(category: str):
    """Raise outside the backend exception handler to discard sensitive context."""

    def decorate[**P, R](operation: Callable[P, R]) -> Callable[P, R]:
        @wraps(operation)
        def guarded(*args: P.args, **kwargs: P.kwargs) -> R:
            try:
                return operation(*args, **kwargs)
            except StoreError:
                raise
            except Exception:
                pass
            raise StoreError(category)

        return guarded

    return decorate


@dataclass(frozen=True)
class CollectionStatus:
    state: str
    count: int
    fingerprint: str


@dataclass(frozen=True)
class StoredFragment:
    parent: DocumentChunk
    embedding: DocumentEmbedding

    @property
    def content(self) -> str:
        e = self.embedding
        return self.parent.content[e.start - self.parent.start : e.end - self.parent.start]

    def metadata(self) -> dict[str, str]:
        return {
            "parent": self.parent.model_dump_json(),
            "fragment": self.embedding.model_dump_json(exclude={"vector"}),
            "chunk_id": self.parent.chunk_id,
        }


def _validate(records: Sequence[StoredFragment], profile: EmbeddingProfile) -> str:
    """Check coverage for each parent and hash the exact float32 storage representation."""
    digest = sha256()
    seen = set()
    progress = {}
    for record in sorted(records, key=lambda r: (r.parent.chunk_id, r.embedding.sequence)):
        c, e = record.parent, record.embedding
        parent, sequence, start = progress.get(c.chunk_id, (c, 0, c.start))
        if (
            parent != c
            or e.chunk_id != c.chunk_id
            or e.profile != profile
            or e.sequence != sequence
            or e.start != start
            or e.end > c.end
            or e.headings != c.headings
            or e.record_id != c.record_id
            or not record.content.strip()
            or e.fragment_id in seen
            or e.fragment_id != fragment_id(profile, c.chunk_id, e.start, e.end)
        ):
            raise StoreError("invalid_association")
        seen.add(e.fragment_id)
        progress[c.chunk_id] = (c, sequence + 1, e.end)
        for value in record.metadata().values():
            digest.update(sha256(value.encode()).digest())
        digest.update(pack(f"<{profile.dimensions}f", *e.vector))
    if not records or any(end != c.end for c, _, end in progress.values()):
        raise StoreError("incomplete_coverage")
    return digest.hexdigest()


def _matches(records: Sequence[StoredFragment], stored: dict[str, StoredFragment]) -> bool:
    # Cosine indexing can slightly renormalize float32 components.
    return len(records) == len(stored) and all(
        (saved := stored.get(record.embedding.fragment_id)) is not None
        and saved.metadata() == record.metadata()
        and math.dist(saved.embedding.vector, record.embedding.vector) <= 1e-4
        for record in records
    )


def _prepare(root: str | Path, provider: EmbeddingProvider) -> list[StoredFragment]:
    chunks = chunk_documents(root)
    parents = {c.chunk_id: c for c in chunks}
    rows = provider.embed_documents(tuple(chunks))
    if len(parents) != len(chunks) or {e.chunk_id for e in rows} != parents.keys():
        raise StoreError("invalid_parents")
    records = []
    for row in rows:
        if type(row) is not DocumentEmbedding or any(type(v) is not float for v in row.vector):
            raise StoreError("invalid_embedding")
        checked = DocumentEmbedding.model_validate(row.model_dump(warnings="error"))
        records.append(StoredFragment(parents[checked.chunk_id], checked))
    return records


def _directory(storage: str | Path) -> Path:
    if not isinstance(storage, (str, Path)) or not str(storage).strip():
        raise StoreError("unsafe_storage")
    base = Path(storage)
    if (
        ".." in base.parts
        or not base.absolute().name
        or base.drive.startswith("\\\\")
        or (base.drive and not base.is_absolute())
    ):
        raise StoreError("unsafe_storage")
    path = base.absolute() / _NAME
    for p in (*path.parents, path):
        if p.is_symlink() or p.is_junction():
            raise StoreError("unsafe_storage")
    marker = path / ".ai-qa-store"
    if path.exists():
        if (
            not marker.is_file()
            or any(f.is_symlink() or f.is_junction() for f in path.rglob("*"))
            or marker.read_text() != _NAME
        ):
            raise StoreError("unsafe_storage")
    else:
        path.mkdir(parents=True)
        marker.write_text(_NAME)
    return path


def _client(path: Path):
    # Chroma creates global Settings during import. Isolate that first dotenv lookup.
    with TemporaryDirectory() as temp, chdir(temp):
        try:
            import chromadb
        except ImportError:
            chromadb = None
        if chromadb is None:
            raise StoreError("missing_chromadb")
        settings = chromadb.Settings(
            _env_file=None,
            anonymized_telemetry=False,
            allow_reset=False,
            chroma_api_impl="chromadb.api.rust.RustBindingsAPI",
            chroma_otel_collection_endpoint="",
        )
        return chromadb.PersistentClient(path=str(path), settings=settings)


class ChromaStore:
    """Use one context manager at a time for a dedicated local index."""

    @_guard("open_failed")
    def __init__(self, storage: str | Path, profile: EmbeddingProfile) -> None:
        self._profile = EmbeddingProfile.model_validate(profile.model_dump(warnings="error"))
        self._identity = {
            "owner": _NAME,
            "profile": self._profile.model_dump_json(),
            "fingerprint": self._profile.fingerprint,
        }
        self._client = _client(_directory(storage))
        try:
            if _NAME not in {c.name for c in self._client.list_collections()}:
                self._client.create_collection(
                    _NAME,
                    embedding_function=None,
                    configuration={"hnsw": {"space": "cosine"}},
                    metadata=self._identity | {"state": "empty", "manifest": "-"},
                )
            self.inspect()
        except Exception:
            self._client.close()
            raise

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    @_guard("close_failed")
    def close(self) -> None:
        self._client.close()

    def _collection(self):
        collection = self._client.get_collection(_NAME, embedding_function=None)
        meta = collection.metadata or {}
        config = collection.configuration_json
        if (
            any(meta.get(k) != v for k, v in self._identity.items())
            or meta.get("state") not in {"empty", "incomplete", "ready"}
            or not meta.get("manifest")
            or config["hnsw"]["space"] != "cosine"
            # 1.5.9 serializes explicit None as legacy. Inspect raw JSON to
            # avoid constructing any embedding function from a stored config.
            or config.get("embedding_function") != {"type": "legacy"}
        ):
            raise StoreError("incompatible_collection")
        return collection

    def _read(self, collection, manifest: str | None) -> dict[str, StoredFragment]:
        result = collection.get(include=["documents", "metadatas", "embeddings"])
        records = {}
        for key, text, meta, vector in zip(
            result["ids"],
            result["documents"],
            result["metadatas"],
            result["embeddings"],
            strict=True,
        ):
            c = DocumentChunk.model_validate_json(meta["parent"])
            e = DocumentEmbedding.model_validate_json(
                json.dumps(json.loads(meta["fragment"]) | {"vector": vector.tolist()})
            )
            record = StoredFragment(c, e)
            if (
                key != e.fragment_id
                or key in records
                or text != record.content
                or meta != record.metadata()
            ):
                raise StoreError("invalid_record")
            records[key] = record
        digest = _validate(list(records.values()), self._profile)
        if len(records) != collection.count() or (manifest is not None and digest != manifest):
            raise StoreError("invalid_manifest")
        return records

    @_guard("inspection_failed")
    def inspect(self) -> CollectionStatus:
        collection = self._collection()
        state = collection.metadata["state"]
        count = collection.count()
        if state == "ready":
            self._read(collection, collection.metadata["manifest"])
        elif state == "empty" and count:
            raise StoreError("invalid_manifest")
        return CollectionStatus(state, count, self._profile.fingerprint)

    @_guard("read_failed")
    def records(self) -> dict[str, StoredFragment]:
        collection = self._collection()
        if collection.metadata["state"] != "ready":
            raise StoreError("not_ready")
        return self._read(collection, collection.metadata["manifest"])

    def get(self, identifier: str) -> StoredFragment | None:
        if type(identifier) is not str:
            raise StoreError("invalid_id")
        return self.records().get(identifier)

    def check_query(self, query: QueryEmbedding) -> None:
        """Validate readiness and vector compatibility without performing retrieval."""
        self._query_records(query)

    @_guard("invalid_query")
    def _query_records(self, query: QueryEmbedding) -> dict[str, StoredFragment]:
        if type(query) is not QueryEmbedding or any(type(v) is not float for v in query.vector):
            raise StoreError("invalid_query")
        if query.profile != self._profile:
            raise StoreError("incompatible_profile")
        QueryEmbedding.model_validate(query.model_dump(warnings="error"))
        return self.records()

    def index(self, root: str | Path, provider: EmbeddingProvider) -> CollectionStatus:
        return self._write(root, provider, False)

    @_guard("search_failed")
    def search(
        self,
        root: str | Path,
        query: QueryEmbedding,
        limit: int,
        *,
        lexical_query: str | None = None,
        min_similarity: float = 0.35,
    ) -> list[tuple[StoredFragment, float]]:
        """Return verified candidates with cosine distances, optionally ordered by RRF."""
        if type(limit) is not int or not 1 <= limit <= 100:
            raise StoreError("invalid_limit")
        records = self._query_records(query)
        current = {c.chunk_id: c for c in chunk_documents(root)}
        if current != {r.parent.chunk_id: r.parent for r in records.values()}:
            raise StoreError("stale_index")
        count = min(limit, len(records))
        response = self._collection().query(
            query_embeddings=[list(query.vector)], n_results=count, include=["distances"]
        )
        if not isinstance(response, dict):
            raise StoreError("invalid_response")
        for field in ("ids", "distances"):
            batch = response.get(field)
            if (
                not isinstance(batch, list)
                or len(batch) != 1
                or not isinstance(batch[0], list)
                or len(batch[0]) != count
            ):
                raise StoreError("invalid_response")
        hits = []
        seen = set()
        for key, distance in zip(response["ids"][0], response["distances"][0], strict=True):
            if type(key) is not str or key not in records or key in seen:
                raise StoreError("invalid_neighbor")
            seen.add(key)
            row = records[key]
            expected = _distance(row, query)
            if (
                type(distance) not in (int, float)
                or not math.isfinite(distance)
                or not -1e-6 <= distance <= 2.000001
                or abs(distance - expected) > 1e-5
            ):
                raise StoreError("invalid_distance")
            hits.append((row, float(distance)))
        hits.sort(key=lambda hit: (hit[1], hit[0].embedding.fragment_id))
        # Lexical matches cannot rescue a query that failed semantic admission.
        if lexical_query is None or not hits or 1 - hits[0][1] < min_similarity:
            return hits
        lexical = bm25(lexical_query, {k: row.content for k, row in records.items()}, limit)
        distances = {r.embedding.fragment_id: d for r, d in hits}
        order = fuse(list(distances), lexical)[:limit]
        for key in order:
            if key not in distances:
                distances[key] = _distance(records[key], query)
        return [(records[key], distances[key]) for key in order]

    def rebuild(
        self, root: str | Path, provider: EmbeddingProvider, *, confirm: bool = False
    ) -> CollectionStatus:
        if confirm is not True:
            raise StoreError("confirmation_required")
        return self._write(root, provider, True)

    @_guard("index_failed")
    def _write(
        self, root: str | Path, provider: EmbeddingProvider, rebuild: bool
    ) -> CollectionStatus:
        collection = self._collection()
        if provider.profile != self._profile:
            raise StoreError("incompatible_profile")
        records = _prepare(root, provider)
        manifest = _validate(records, self._profile)
        if (
            not rebuild
            and collection.metadata["state"] == "ready"
            and _matches(records, self._read(collection, collection.metadata["manifest"]))
        ):
            return self.inspect()
        keys = [r.embedding.fragment_id for r in records]
        stale = set(collection.get(include=[])["ids"])
        if not rebuild:
            stale.difference_update(keys)
        collection.modify(metadata=self._identity | {"state": "incomplete", "manifest": manifest})
        if stale:
            collection.delete(ids=sorted(stale))
        collection.upsert(
            ids=keys,
            documents=[r.content for r in records],
            embeddings=[list(r.embedding.vector) for r in records],
            metadatas=[r.metadata() for r in records],
        )
        stored = self._read(collection, None)
        if not _matches(records, stored):
            raise StoreError("write_mismatch")
        collection.modify(
            metadata=self._identity
            | {
                "state": "ready",
                "manifest": _validate(list(stored.values()), self._profile),
            }
        )
        return self.inspect()

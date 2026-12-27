"""Offline Markdown ingestion for the SauceDemo knowledge base."""

from .chunker import chunk_documents
from .errors import DocumentLoadError, MetadataError
from .fixtures import (
    FixtureResult,
    Found,
    LookupFailure,
    ProductFixture,
    UserFixture,
    lookup_product,
    lookup_user,
)
from .loader import load_documents
from .models import (
    ChunkingConfig,
    DocumentChunk,
    DocumentMetadata,
    LoadedDocument,
    ResolvedSource,
    SectionOverride,
    SourceCatalog,
    SourceFile,
)

__all__ = [
    "ChunkingConfig",
    "DocumentChunk",
    "DocumentLoadError",
    "DocumentMetadata",
    "FixtureResult",
    "Found",
    "LoadedDocument",
    "LookupFailure",
    "MetadataError",
    "ProductFixture",
    "ResolvedSource",
    "SectionOverride",
    "SourceCatalog",
    "SourceFile",
    "UserFixture",
    "chunk_documents",
    "load_documents",
    "lookup_product",
    "lookup_user",
]

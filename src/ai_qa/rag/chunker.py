"""Deterministic, section-local Markdown chunking."""

import re
from collections.abc import Iterator
from hashlib import sha256
from pathlib import Path

from .loader import load_documents
from .models import ChunkingConfig, DocumentChunk, LoadedDocument
from .provenance import Section, iter_sections

_BREAKS = (re.compile(r"\r?\n[ \t]*\r?\n"), re.compile(r"\n"), re.compile(r"\s"))


def _spans(body: str, section: Section, config: ChunkingConfig) -> Iterator[tuple[int, int]]:
    start = previous_end = section.start
    while start < section.end:
        end = min(start + config.chunk_size, section.end)
        if end < section.end:
            # Avoid tiny fragments and always advance beyond the overlap.
            lower = start + max(config.chunk_size // 2, config.overlap + 1)
            for pattern in _BREAKS:
                matches = pattern.finditer(body, lower - 1, end)
                boundary = max((match.end() for match in matches), default=0)
                if boundary:
                    end = boundary
                    break
        if body[previous_end:end].strip():
            yield start, end
            start = end - config.overlap
        else:
            # Never emit a whitespace-only window or repeat only old text.
            start = end
        previous_end = end
        if end == section.end:
            break


def _chunks(document: LoadedDocument, config: ChunkingConfig) -> Iterator[DocumentChunk]:
    meta = document.metadata
    fingerprint = sha256(document.model_dump_json().encode()).hexdigest()
    prefix = f"v1:{fingerprint}:{config.chunk_size}:{config.overlap}"
    sequence = 0
    for section in iter_sections(document):
        sources = {
            key: document.resolved_sources[key]
            for key in section.source_refs
            if key in document.resolved_sources
        }
        for start, end in _spans(document.content, section, config):
            yield DocumentChunk(
                chunk_id=sha256(f"{prefix}:{start}:{end}".encode()).hexdigest(),
                document_id=meta.document_id,
                version=meta.version,
                source_path=document.source_path,
                sequence=sequence,
                start=start,
                end=end,
                content=document.content[start:end],
                headings=section.headings,
                record_id=section.record_id,
                evidence_class=section.evidence_class,
                verification_status=section.verification_status,
                deployment_status=meta.deployment_status,
                stakeholder_authority=meta.stakeholder_authority,
                trust=meta.trust,
                source_refs=section.source_refs,
                resolved_sources=sources,
            )
            sequence += 1


def chunk_documents(root: str | Path, config: ChunkingConfig | None = None) -> list[DocumentChunk]:
    """Load a fresh corpus and return chunks ordered by relative path and body offset."""
    config = ChunkingConfig() if config is None else ChunkingConfig.model_validate(config)
    return [chunk for doc in load_documents(root) for chunk in _chunks(doc, config)]

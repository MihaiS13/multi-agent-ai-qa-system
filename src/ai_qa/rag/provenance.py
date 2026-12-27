"""Check references and override scopes without producing chunks."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from .errors import MetadataError
from .models import Evidence, LoadedDocument, ResolvedSource, Verification

# Project paths and fixture IDs are symbolic citations, never filesystem inputs.
_PROJECT_PATHS = {
    "docs/PROJECT_PLAN.md",
    "docs/REQUIREMENTS.md",
    "docs/ARCHITECTURE.md",
    "docs/AGENT_SPECIFICATIONS.md",
}
_FIXTURES = {"SD-DOC-USERS", "SD-DOC-PRODUCTS"}
_SIMULATED = {
    "REQ": "simulated_requirement",
    "FS": "simulated_specification",
    "AC": "simulated_criterion",
    "BR": "simulated_rule",
    "WF": "simulated_workflow",
}
_DOCUMENT_CLASSES = {
    **_SIMULATED,
    "OV": "project_guidance",
    "TEST": "project_guidance",
    "ISSUES": "verification_gap",
}
_STATUS = {
    "project_guidance": "proposed",
    "verification_gap": "open",
    "source_inventory": "source_verified",
    "source_observation": "source_verified",
}
_RECORD = re.compile(r"SD-([A-Z]+)-[0-9]+(?=\s|$)")


@dataclass(frozen=True)
class Section:
    start: int
    end: int
    headings: tuple[str, ...]
    record_id: str | None
    evidence_class: Evidence
    verification_status: Verification
    source_refs: tuple[str, ...]


def _headings(body: str) -> Iterator[tuple[int, int, str]]:
    """Recognize the baseline's ATX headings outside backtick and tilde fences."""
    fence = ""
    offset = 0
    for raw in body.splitlines(keepends=True):
        start = offset
        offset += len(raw)
        line = raw.splitlines()[0]
        if fence:
            if re.fullmatch(rf" {{0,3}}{fence}{fence[0]}*[ \t]*", line):
                fence = ""
            continue
        if opening := re.match(r" {0,3}(`{3,}|~{3,})", line):
            fence = opening[1]
        elif heading := re.match(r" {0,3}(#{1,6})[ \t]+(.+)", line):
            title = re.sub(r"[ \t]+#+[ \t]*$", "", heading[2]).strip()
            yield start, len(heading[1]), title


def resolve_catalog(documents: dict[str, LoadedDocument]) -> dict[str, ResolvedSource]:
    """Expand the shared source catalog once, after discovery of all document IDs."""
    overview = documents.get("SD-DOC-OV")
    if not overview or not (catalog := overview.metadata.source_catalog):
        return {}
    return {
        alias: ResolvedSource(
            url=file.url,
            sha256=file.sha256,
            commit=catalog.commit,
            retrieved_on=catalog.retrieved_on,
            catalog_version=overview.metadata.version,
        )
        for alias, file in catalog.files.items()
    }


def validate_provenance(
    document: LoadedDocument,
    documents: dict[str, LoadedDocument],
    catalog: dict[str, ResolvedSource],
) -> LoadedDocument:
    """Check inherited combinations and retain the original sparse overrides."""
    meta = document.metadata
    path = document.source_path
    resolved = {}
    if meta.document_id in _FIXTURES:
        raise MetadataError("reserved_fixture_id", path)
    expected = _DOCUMENT_CLASSES.get(meta.document_id.removeprefix("SD-DOC-"))
    if expected and meta.evidence_class != expected:
        raise MetadataError("invalid_classification", path)

    def check(evidence: str, status: str, refs: tuple[str, ...]) -> None:
        if status != _STATUS.get(evidence, "unverified"):
            raise MetadataError("invalid_classification", path)
        if len(set(refs)) != len(refs):
            raise MetadataError("duplicate_reference", path)
        for ref in refs:
            if ref in catalog:
                resolved[ref] = catalog[ref]
            elif ref == meta.document_id or (
                ref not in documents and ref not in _PROJECT_PATHS and ref not in _FIXTURES
            ):
                raise MetadataError("unresolved_reference", path)
        if status == "source_verified" and not any(ref in catalog for ref in refs):
            raise MetadataError("missing_source_pin", path)

    for section in iter_sections(document):
        check(section.evidence_class, section.verification_status, section.source_refs)
    return LoadedDocument(
        source_path=path, metadata=meta, content=document.content, resolved_sources=resolved
    )


def iter_sections(document: LoadedDocument) -> Iterator[Section]:
    """Resolve each body span using the nearest enclosing heading's defaults."""
    meta = document.metadata
    path = document.source_path
    headings = list(_headings(document.content))
    if headings and not document.content[: headings[0][0]].strip():
        # Keep leading blank lines with the first heading, never as an empty chunk.
        _, level, title = headings[0]
        headings[0] = (0, level, title)
    ends = [offset for offset, _, _ in headings] + [len(document.content)]
    # Include even an empty preamble so the loader always checks document defaults.
    current = Section(
        0, ends[0], (), None, meta.evidence_class, meta.verification_status, meta.source_refs
    )
    yield current
    stack = [(0, current)]
    seen = set()
    for (start, level, title), end in zip(headings, ends[1:], strict=True):
        while stack[-1][0] >= level:
            stack.pop()
        parent = stack[-1][1]
        record = _RECORD.match(title)
        key = record[0] if record else title
        evidence = parent.evidence_class
        status = parent.verification_status
        refs = parent.source_refs
        if override := meta.section_overrides.get(key):
            if key in seen:
                raise MetadataError("ambiguous_override", path)
            seen.add(key)
            evidence = override.evidence_class or evidence
            status = override.verification_status or status
            refs = override.source_refs or refs
        if record and record[1] in _SIMULATED and evidence != _SIMULATED[record[1]]:
            raise MetadataError("invalid_classification", path)
        if status == "source_verified" and any(
            ancestor.evidence_class.startswith("simulated_") for _, ancestor in stack
        ):
            raise MetadataError("invalid_classification", path)
        current = Section(
            start,
            end,
            (*parent.headings, title),
            key if record else parent.record_id,
            evidence,
            status,
            refs,
        )
        stack.append((level, current))
        yield current
    if seen != meta.section_overrides.keys():
        raise MetadataError("unmatched_override", path)

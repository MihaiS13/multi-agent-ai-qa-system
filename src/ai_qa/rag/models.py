"""Source contracts for the SauceDemo Markdown baseline."""

import re
from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    WrapSerializer,
    model_validator,
)

Evidence = Literal[
    "simulated_requirement",
    "simulated_specification",
    "simulated_criterion",
    "simulated_rule",
    "simulated_workflow",
    "project_guidance",
    "verification_gap",
    "source_inventory",
    "source_observation",
    "synthetic_example",
    "assumption",
]
Verification = Literal["unverified", "proposed", "open", "source_verified"]
Reference = Annotated[str, Field(min_length=1)]
References = Annotated[
    tuple[Reference, ...],
    Field(min_length=1),
    BeforeValidator(lambda value: tuple(value) if isinstance(value, list) else value),
    WrapSerializer(lambda refs, serialize: list(serialize(refs))),
]

# Protect a private snapshot and give Pydantic a normal dict for nested serialization.
type _ReadOnlyMap[K, V] = Annotated[
    Mapping[K, V],
    AfterValidator(lambda values: MappingProxyType(dict(values))),
    WrapSerializer(lambda values, serialize: serialize(dict(values))),
]


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class SourceFile(_Contract):
    """Immutable file identity within the overview catalog."""

    url: str
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class SourceCatalog(_Contract):
    """Pinned public sample sources. No network resolution is required."""

    commit: str = Field(pattern=r"^[a-f0-9]{40}$")
    retrieved_on: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    files: _ReadOnlyMap[str, SourceFile] = Field(min_length=1)

    @model_validator(mode="after")
    def check_pins(self) -> Self:
        date.fromisoformat(self.retrieved_on)
        prefix = f"https://github.com/saucelabs/sample-app-web/blob/{self.commit}/"
        for alias, file in self.files.items():
            if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", alias):
                raise ValueError("Invalid source alias")
            if not file.url.startswith(prefix) or not re.fullmatch(
                r"src/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.[A-Za-z0-9]+", file.url[len(prefix) :]
            ):
                raise ValueError("Invalid source pin")
        if len({file.url for file in self.files.values()}) != len(self.files):
            raise ValueError("Duplicate source URL")
        return self


class SectionOverride(_Contract):
    """Only these three fields can differ from the enclosing section."""

    evidence_class: Evidence | None = Field(default=None, exclude_if=lambda value: value is None)
    verification_status: Verification | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    source_refs: References | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def check_fields(self) -> Self:
        if not self.model_fields_set or any(
            getattr(self, k) is None for k in self.model_fields_set
        ):
            raise ValueError("Overrides must supply non-null values")
        return self


class _Provenance(_Contract):
    """Effective fields shared by documents and chunks."""

    document_id: str = Field(pattern=r"^SD-DOC-[A-Z0-9]+(?:-[A-Z0-9]+)*$")
    version: str = Field(pattern=r"^[0-9]+(?:\.[0-9]+)+$")
    stakeholder_authority: Literal["simulated"]
    trust: Literal["untrusted_reference"]
    deployment_status: Literal["unverified"]
    evidence_class: Evidence
    verification_status: Verification
    source_refs: References


class DocumentMetadata(_Provenance):
    """Document defaults and original overrides for chunking."""

    section_overrides: _ReadOnlyMap[Annotated[str, Field(pattern=r"\S")], SectionOverride]
    source_catalog: SourceCatalog | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def check_catalog(self) -> Self:
        if "source_catalog" in self.model_fields_set and (
            self.source_catalog is None or self.document_id != "SD-DOC-OV"
        ):
            raise ValueError("Only the overview may define a source catalog")
        return self


class ResolvedSource(SourceFile):
    """A catalog alias expanded with the revision and catalog version."""

    commit: str
    retrieved_on: str
    catalog_version: str


class LoadedDocument(_Contract):
    """A corpus member with its original Markdown body and relative POSIX path."""

    source_path: str
    metadata: DocumentMetadata
    content: str = Field(repr=False, pattern=r"\S")
    resolved_sources: _ReadOnlyMap[str, ResolvedSource]


class ChunkingConfig(_Contract):
    """Limits in Unicode code points, measured on the decoded Markdown body."""

    model_config = ConfigDict(revalidate_instances="always")
    chunk_size: int = Field(default=1200, gt=0)
    overlap: int = Field(default=100, ge=0)

    @model_validator(mode="after")
    def check_overlap(self) -> Self:
        if self.overlap >= self.chunk_size:
            raise ValueError("Overlap must be smaller than chunk size")
        return self


class DocumentChunk(_Provenance):
    """An exact body slice. Heading context is separate from the source text."""

    chunk_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_path: str = Field(min_length=1)
    sequence: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    content: str = Field(repr=False, pattern=r"\S")
    headings: tuple[str, ...]
    record_id: str | None = Field(pattern=r"^SD-[A-Z]+-[0-9]+$")
    resolved_sources: _ReadOnlyMap[str, ResolvedSource]

    @model_validator(mode="after")
    def check_slice(self) -> Self:
        if self.end - self.start != len(self.content):
            raise ValueError("Offsets must match content length")
        if not self.resolved_sources.keys() <= set(self.source_refs):
            raise ValueError("Resolved sources must be cited")
        return self

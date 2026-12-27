"""Loader failures with bounded, corpus-relative diagnostics."""


class DocumentLoadError(Exception):
    """An invalid root or file prevented loading the complete corpus."""

    def __init__(self, category: str, source_path: str = ".") -> None:
        self.category = category
        self.source_path = source_path
        super().__init__(f"{category}: {source_path!r}")


class MetadataError(DocumentLoadError):
    """A document or its provenance failed validation."""

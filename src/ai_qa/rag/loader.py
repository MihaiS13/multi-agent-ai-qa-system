"""Atomic, offline loading of the complete Markdown corpus."""

import json
import re
import stat
from pathlib import Path

from pydantic import ValidationError

from .errors import DocumentLoadError, MetadataError
from .models import DocumentMetadata, LoadedDocument
from .provenance import resolve_catalog, validate_provenance

_FRONT = re.compile(r"\A---\r?\n(.*?)^---(?:\r?\n|\Z)", re.MULTILINE | re.DOTALL)


class _DuplicateKey(ValueError):
    pass


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise _DuplicateKey
    return result


def _discover(root: Path) -> tuple[Path, list[Path]]:
    """Walk explicitly so unreadable subdirectories cannot disappear from the result."""
    if ".." in root.parts:
        raise DocumentLoadError("unsafe_root")
    files = []
    try:
        if root.is_symlink() or root.is_junction():
            raise DocumentLoadError("unsafe_root")
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise DocumentLoadError("invalid_root")
        directories = [root]
        while directories:
            directory = directories.pop()
            if directory.resolve(strict=True) != directory:
                raise DocumentLoadError("unsafe_link", directory.relative_to(root).as_posix())
            for path in sorted(directory.iterdir()):
                relative = path.relative_to(root)
                mode = path.lstat().st_mode
                if stat.S_ISLNK(mode) or path.is_junction():
                    raise DocumentLoadError("unsafe_link", relative.as_posix())
                if stat.S_ISDIR(mode):
                    directories.append(path)
                elif path.suffix.casefold() == ".md":
                    if not stat.S_ISREG(mode) or not path.resolve(strict=True).is_relative_to(root):
                        raise DocumentLoadError("unsafe_file", relative.as_posix())
                    files.append(relative)
    except OSError, ValueError:
        raise DocumentLoadError("discovery_failed") from None
    if not files:
        raise DocumentLoadError("empty_corpus")
    return root, sorted(files, key=Path.as_posix)


def _read(root: Path, relative: Path) -> LoadedDocument:
    name = relative.as_posix()
    path = root / relative
    try:
        if path.resolve(strict=True) != path:
            raise DocumentLoadError("unsafe_link", name)
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise DocumentLoadError("invalid_utf8", name) from None
    except OSError:
        raise DocumentLoadError("read_failed", name) from None
    front = _FRONT.match(text)
    if not front:
        raise MetadataError("invalid_front_matter", name)
    body = text[front.end() :]
    if not body.strip():
        raise DocumentLoadError("empty_body", name)
    try:
        raw = json.loads(front[1], object_pairs_hook=_unique_object)
        metadata = DocumentMetadata.model_validate(raw)
    except _DuplicateKey:
        raise MetadataError("duplicate_key", name) from None
    except ValidationError:
        raise MetadataError("invalid_metadata", name) from None
    except ValueError, RecursionError:
        raise MetadataError("invalid_json", name) from None
    return LoadedDocument(source_path=name, metadata=metadata, content=body, resolved_sources={})


def _load(root: str | Path) -> list[LoadedDocument]:
    directory, paths = _discover(Path(root))
    documents: dict[str, LoadedDocument] = {}
    for path in paths:
        document = _read(directory, path)
        key = document.metadata.document_id
        if key in documents:
            raise MetadataError("duplicate_document_id", document.source_path)
        documents[key] = document
    catalog = resolve_catalog(documents)
    return [validate_provenance(doc, documents, catalog) for doc in documents.values()]


def load_documents(root: str | Path) -> list[LoadedDocument]:
    """Return all validated Markdown in relative path order, or raise DocumentLoadError."""
    if not isinstance(root, (str, Path)):
        raise DocumentLoadError("invalid_root")
    try:
        return _load(root)
    except DocumentLoadError as exc:
        # Parsing and filesystem exceptions can retain raw inputs even with "from None".
        safe_error = type(exc)(exc.category, exc.source_path)
    raise safe_error

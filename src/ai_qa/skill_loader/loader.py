"""Read repository-controlled instruction text without interpreting its contents."""

import json
import re
import stat
import sys
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType

AGENT_SKILLS = MappingProxyType(
    {
        "AG-002": "requirement-analysis",
        "AG-003": "knowledge-retrieval",
        "AG-004": "browser-exploration",
        "AG-005": "test-design",
        "AG-006": "test-review",
        "AG-007": "test-execution",
        "AG-008": "failure-analysis",
    }
)

_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class SkillLoadError(Exception):
    """Expose fixed categories only, never paths, content or backend errors."""


@dataclass(frozen=True, slots=True)
class Skill:
    name: str
    description: str = field(repr=False)
    instructions: str = field(repr=False)
    references: tuple[tuple[str, str], ...] = field(repr=False)
    fingerprint: str


def _check(path: Path, *, directory: bool) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        category = "missing_directory" if directory else "missing_file"
    except OSError, ValueError:
        category = "unreadable"
    else:
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise SkillLoadError("unsafe_path")
        if directory and stat.S_ISDIR(info.st_mode):
            return
        if not directory and stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            return
        raise SkillLoadError("unsafe_path")
    raise SkillLoadError(category)


def _read(path: Path, limit: int) -> tuple[str, int]:
    _check(path, directory=False)
    try:
        with path.open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise SkillLoadError("content_limit")
        text = raw.decode("utf-8").replace("\r\n", "\n")
    except UnicodeError:
        category = "invalid_content"
    except OSError:
        category = "unreadable"
    else:
        if not text.strip() or "\0" in text or "\r" in text:
            raise SkillLoadError("invalid_content")
        return text, len(raw)
    raise SkillLoadError(category)


def _parse(text: str) -> tuple[str, str, str]:
    """Accept only two single-line plain YAML scalars, without YAML evaluation."""
    lines = text.split("\n", 4)
    if len(lines) != 5 or lines[0] != "---" or lines[3] != "---":
        raise SkillLoadError("invalid_metadata")
    fields = {}
    for line in lines[1:3]:
        key, separator, value = line.partition(": ")
        if not separator or key not in {"name", "description"} or key in fields:
            raise SkillLoadError("invalid_metadata")
        fields[key] = value.strip(" ")
    name = fields["name"]
    description = fields["description"]
    if (
        len(name) > 64
        or not _SLUG.fullmatch(name)
        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 .,'()/-]{0,1023}", description)
        or description.casefold() in {"yes", "no", "true", "false", "null", "on", "off"}
    ):
        raise SkillLoadError("invalid_metadata")
    if not lines[4].strip():
        raise SkillLoadError("invalid_content")
    return name, description, lines[4]


class SkillLoader:
    """The root is application configuration. Callers select IDs, never paths."""

    def __init__(
        self,
        root: str | Path,
        *,
        max_bytes: int = 32768,
        reference_bytes: int = 8192,
        max_references: int = 4,
    ) -> None:
        if not isinstance(root, (str, Path)) or not str(root).strip() or ".." in Path(root).parts:
            raise SkillLoadError("invalid_root")
        if any(
            type(n) is not int or not 0 < n < sys.maxsize for n in (max_bytes, reference_bytes)
        ) or (type(max_references) is not int or max_references < 0):
            raise SkillLoadError("invalid_limits")
        self._root = Path(root).absolute()
        self._max_bytes = max_bytes
        self._reference_bytes = reference_bytes
        self._max_references = max_references

    def _check_root(self) -> None:
        for directory in reversed(self._root.parents):
            _check(directory, directory=True)
        _check(self._root, directory=True)

    def discover(self) -> tuple[str, ...]:
        """Validate installed definitions and return sorted identifiers only."""
        self._check_root()
        try:
            entries = sorted(self._root.iterdir())
        except OSError:
            entries = None
        if entries is None:
            raise SkillLoadError("unreadable")
        names = set()
        mismatch = False
        for directory in entries:
            if directory.name not in AGENT_SKILLS.values():
                raise SkillLoadError("unknown_skill")
            _check(directory, directory=True)
            text, _ = _read(directory / "SKILL.md", self._max_bytes)
            name, _, _ = _parse(text)
            if name in names:
                raise SkillLoadError("duplicate_skill")
            names.add(name)
            mismatch |= name != directory.name
        if mismatch:
            raise SkillLoadError("name_mismatch")
        return tuple(sorted(names))

    def for_agent(self, agent_id: str, *, references: tuple[str, ...] = ()) -> Skill:
        if type(agent_id) is not str or agent_id not in AGENT_SKILLS:
            raise SkillLoadError("unmapped_agent")
        return self.load(AGENT_SKILLS[agent_id], references=references)

    def load(self, skill_id: str, *, references: tuple[str, ...] = ()) -> Skill:
        if type(skill_id) is not str or skill_id not in AGENT_SKILLS.values():
            raise SkillLoadError("unknown_skill")
        if type(references) is not tuple or len(references) > self._max_references:
            raise SkillLoadError("invalid_references")
        for filename in references:
            if (
                type(filename) is not str
                or len(filename) > 67
                or not filename.endswith(".md")
                or not _SLUG.fullmatch(filename[:-3])
                or re.fullmatch(r"con|aux|prn|nul|(?:com|lpt)[0-9]", filename[:-3])
            ):
                raise SkillLoadError("unsafe_reference")
        if len(set(references)) != len(references):
            raise SkillLoadError("invalid_references")

        self._check_root()
        directory = self._root / skill_id
        _check(directory, directory=True)
        text, used = _read(directory / "SKILL.md", self._max_bytes)
        name, description, body = _parse(text)
        if name != skill_id:
            raise SkillLoadError("name_mismatch")
        extras = []
        if references:
            _check(directory / "references", directory=True)
        for filename in sorted(references):
            content, size = _read(
                directory / "references" / filename,
                min(self._reference_bytes, self._max_bytes - used),
            )
            used += size
            extras.append((filename, content))
        payload = json.dumps([text, extras], separators=(",", ":")).encode()
        return Skill(name, description, body, tuple(extras), sha256(payload).hexdigest())

"""Frozen, AI-assisted judgments. Keep outside the semantic corpus."""

import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from scripts.retrieval_smoke import CASES

from ai_qa.rag import DocumentChunk
from ai_qa.rag.loader import _unique_object

DATA = Path(__file__).with_name("v1.1.jsonl")
PIN = "2ffe1400fcbfb580b5a082f44e710d3d5b2e1c3b3937934167cdecb6c980ce0c"
Text = Annotated[str, Field(pattern=r"\S")]
Category = Literal[
    "authentication",
    "session",
    "inventory",
    "details",
    "sorting",
    "cart",
    "checkout",
    "cancellation",
    "pricing",
    "completion",
    "scope",
    "deployment",
    "ambiguous",
    "unsupported",
    "unrelated",
]


class Case(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)
    id: str = Field(pattern=r"^RAG-[0-9]{3}$")
    split: Literal["development", "held_out"]
    category: Category
    family: Text
    difficulty: Literal["easy", "medium", "hard"]
    type: Literal["single", "multi", "scope", "deployment", "gap", "clarify", "abstain"]
    expected: Literal["retrieve", "limitation", "clarify", "abstain"]
    query: Text
    grades: dict[str, Annotated[int, Field(ge=1, le=2)]]
    groups: list[list[str]]
    confusable: list[str]
    rationale: Text

    @model_validator(mode="after")
    def consistent(self) -> Self:
        expected = {
            "single": "retrieve",
            "multi": "retrieve",
            "scope": "limitation",
            "gap": "limitation",
            "deployment": "limitation",
        }.get(self.type, self.type)
        direct = {key for key, v in self.grades.items() if v == 2}
        members = [key for g in self.groups for key in g]
        if (
            self.expected != expected
            or bool(direct) != (expected in {"retrieve", "limitation"})
            or set(members) != direct
            or len(set(members)) != len(members)
            or any(not g for g in self.groups)
            or (self.type == "multi") != (len(self.groups) > 1)
            or (self.type == "abstain" and self.grades)
            or (self.type == "clarify" and not self.grades)
            or set(self.confusable) & self.grades.keys()
            or (
                self.type == "deployment"
                and any(not k.startswith("SD-DOC-ISSUES#") for k in direct)
            )
        ):
            raise ValueError("inconsistent judgments")
        return self


def references(c: DocumentChunk) -> list[str]:
    if c.record_id:
        return [c.record_id]
    prefix = c.document_id + "#"
    return [prefix + c.headings[-1]] + [
        prefix + k for k in re.findall(r"(?m)^\| (SD-GAP-\d+) \|", c.content)
    ]


def fingerprint(cases: list[Case]) -> str:
    data = json.dumps([c.model_dump() for c in cases], sort_keys=True, separators=(",", ":"))
    return sha256(data.encode()).hexdigest()


def validate(cases: list[Case], chunks: list[DocumentChunk]) -> None:
    def normalize(s: str) -> str:
        return " ".join(re.findall(r"\w+", s.casefold()))

    seen = {normalize(q) for _, q, _ in CASES}
    families = {}
    valid = {k for c in chunks for k in references(c)}
    ids = set()
    for c in cases:
        query = normalize(c.query)
        if not query or c.id in ids or query in seen:
            raise ValueError("duplicate or empty case")
        if families.setdefault(c.family, c.split) != c.split:
            raise ValueError("family leakage")
        if not (set(c.grades) | set(c.confusable)) <= valid:
            raise ValueError("unknown source")
        if re.search(
            r"(?i)(?:password|token|secret|api.key)\s*[:=]|bearer\s+|\b\w+@\w+|\b\w+_\w+\b",
            c.query + " " + c.rationale,
        ):
            raise ValueError("credential-like text")
        ids.add(c.id)
        seen.add(query)


def load_cases(chunks: list[DocumentChunk]) -> list[Case]:
    cases = [
        Case.model_validate(json.loads(line, object_pairs_hook=_unique_object))
        for line in DATA.read_text(encoding="utf-8").splitlines()
    ]
    validate(cases, chunks)
    if (
        Counter(c.split for c in cases) != {"development": 70, "held_out": 30}
        or fingerprint(cases) != PIN
    ):
        raise ValueError("dataset changed")
    return cases

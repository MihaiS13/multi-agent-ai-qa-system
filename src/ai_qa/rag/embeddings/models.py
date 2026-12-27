"""Immutable embedding contracts independent of the inference runtime."""

import math
from hashlib import sha256
from typing import Literal, Self

from pydantic import Field, model_validator

from ..models import _Contract


class EmbeddingError(Exception):
    """Only fixed diagnostic categories cross this boundary."""


class EmbeddingInputTooLongError(EmbeddingError):
    """The input cannot fit the active tokenizer budget."""


class EmbeddingConfig(_Contract):
    batch_size: int = Field(default=16, gt=0)


class EmbeddingProfile(_Contract):
    model_id: str = Field(pattern=r"\S")
    revision: str = Field(pattern=r"\S")
    dimensions: int = Field(gt=0)
    max_tokens: int = Field(gt=2)
    normalization: Literal["l2"] = "l2"
    precision: Literal["float32"] = "float32"
    metric: Literal["cosine"] = "cosine"
    preparation: Literal["heading-path-v1", "heading-path-bge-query-v1"] = "heading-path-v1"

    @property
    def fingerprint(self) -> str:
        return sha256(self.model_dump_json().encode()).hexdigest()


class QueryEmbedding(_Contract):
    profile: EmbeddingProfile
    vector: tuple[float, ...] = Field(repr=False)

    @model_validator(mode="after")
    def check_vector(self) -> Self:
        if len(self.vector) != self.profile.dimensions or not math.isclose(
            math.hypot(*self.vector), 1, abs_tol=1e-4
        ):
            raise ValueError("invalid_vector")
        return self


class DocumentEmbedding(QueryEmbedding):
    chunk_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    fragment_id: str = Field(pattern=r"^[a-f0-9]{64}$")
    sequence: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    headings: tuple[str, ...]
    record_id: str | None
    token_count: int = Field(gt=0)

    @model_validator(mode="after")
    def check_fragment(self) -> Self:
        if self.end <= self.start or self.token_count > self.profile.max_tokens:
            raise ValueError("invalid_fragment")
        return self

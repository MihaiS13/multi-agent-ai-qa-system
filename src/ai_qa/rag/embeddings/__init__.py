"""Offline embedding contracts and local adapter."""

from .local import SentenceTransformerProvider
from .models import (
    DocumentEmbedding,
    EmbeddingConfig,
    EmbeddingError,
    EmbeddingInputTooLongError,
    EmbeddingProfile,
    QueryEmbedding,
)
from .provider import EmbeddingProvider

__all__ = [
    "DocumentEmbedding",
    "EmbeddingConfig",
    "EmbeddingError",
    "EmbeddingInputTooLongError",
    "EmbeddingProfile",
    "EmbeddingProvider",
    "QueryEmbedding",
    "SentenceTransformerProvider",
]

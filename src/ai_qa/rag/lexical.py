"""Small-corpus BM25 and deterministic reciprocal rank fusion."""

import math
import re
from collections import Counter

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "can",
        "do",
        "does",
        "for",
        "from",
        "how",
        "i",
        "in",
        "is",
        "it",
        "of",
        "on",
        "or",
        "should",
        "the",
        "to",
        "what",
        "when",
        "where",
        "which",
        "with",
    ]
)


def _terms(text: str) -> list[str]:
    return [t for t in re.findall(r"\w+", text.casefold()) if t not in _STOP]


def bm25(query: str, documents: dict[str, str], limit: int) -> list[str]:
    """Rank unique query terms with positive Robertson IDF, k1=1.2 and b=0.75."""
    terms = sorted(set(_terms(query)))
    if not terms or not documents:
        return []
    counts = {key: Counter(_terms(body)) for key, body in documents.items()}
    size = len(counts)
    average = sum(c.total() for c in counts.values()) / size
    if not average:
        return []
    df = Counter(term for c in counts.values() for term in c)
    weights = {t: math.log((size + 1) / (df[t] + 0.5)) for t in terms}
    scores = {}
    for key, c in counts.items():
        norm = 1.2 * (0.25 + 0.75 * c.total() / average)
        score = sum(weights[t] * 2.2 * c[t] / (c[t] + norm) for t in terms if t in c)
        if score:
            scores[key] = score
    return sorted(scores, key=lambda key: (-scores[key], key))[:limit]


def fuse(semantic: list[str], lexical: list[str]) -> list[str]:
    """Equal weights and a short-list offset of ten. Prefer semantic rank on ties."""
    scores: dict[str, float] = {}
    for order in (semantic, lexical):
        for rank, key in enumerate(order, 1):
            scores[key] = scores.get(key, 0.0) + 1 / (10 + rank)
    return sorted(scores, key=scores.__getitem__, reverse=True)

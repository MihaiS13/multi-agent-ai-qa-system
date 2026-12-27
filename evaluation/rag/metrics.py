"""Macro retrieval metrics. Zero relevance at duplicate positions keeps the original ranks."""

import math
from collections import Counter
from statistics import mean, median

from .dataset import Case


def ranking(case: Case, keys: list[str], k: int) -> dict:
    if not case.groups:
        return {}
    seen = set()
    gains = []
    for key in keys[:k]:
        gains.append(0 if key in seen else case.grades.get(key, 0))
        seen.add(key)
    direct = gains.count(2)

    def dcg(grades: list[int]) -> float:
        return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(grades))

    ideal = sorted(case.grades.values(), reverse=True)[:k]
    covered = sum(bool(set(group) & seen) for group in case.groups)
    return dict(
        precision=direct / k,
        recall=direct / list(case.grades.values()).count(2),
        hit=int(bool(direct)),
        rr=1 / (1 + gains.index(2)) if direct else 0,
        ndcg=dcg(gains) / dcg(ideal),
        coverage=covered / len(case.groups),
        complete=int(covered == len(case.groups)),
    )


def ratio(a: int, b: int) -> float | None:
    return a / b if b else None


def aggregate(rows: list[dict]) -> dict:
    times = sorted(r["ms"] for r in rows)
    # Clarification may legitimately return context or nothing.
    successful = [r for r in rows if r["status"] != "error"]
    binary = [r for r in successful if r["expected"] != "clarify"]
    positives = [r for r in binary if r["expected"] == "abstain"]
    predicted = [r for r in binary if r["status"] == "insufficient_evidence"]
    tp = sum(r["expected"] == "abstain" for r in predicted)
    tn = sum(r["expected"] != "abstain" and r["status"] == "candidates" for r in binary)
    metrics = [r["metrics"] for r in successful if r["metrics"]]
    cites = sum(r["citations"] for r in rows)
    failures = sum(r["status"] == "error" for r in rows)
    return dict(
        n=len(rows),
        successful=len(successful),
        ranked=len(metrics),
        **{key: mean(m[key] for m in metrics) for key in metrics[0]} if metrics else {},
        abstention=dict(
            tp=tp,
            predicted=len(predicted),
            expected=len(positives),
            eligible=len(binary),
            precision=ratio(tp, len(predicted)),
            recall=ratio(tp, len(positives)),
            accuracy=ratio(tp + tn, len(binary)),
        ),
        statuses=dict(Counter(r["status"] for r in rows)),
        failures=dict(Counter(f for r in rows for f in r["issues"])),
        failure_rate=failures / len(rows),
        citations=cites,
        citation_accuracy=ratio(sum(r["correct"] for r in rows), cites),
        provenance_accuracy=ratio(sum(r["preserved"] for r in rows), cites),
        latency_ms=dict(
            mean=mean(times),
            median=median(times),
            p95=times[math.ceil(0.95 * len(times)) - 1],
            maximum=max(times),
        ),
    )


def summarize(rows: list[dict]) -> dict:
    return {
        "overall": aggregate(rows),
        **{
            field: {
                key: aggregate([r for r in rows if r[field] == key])
                for key in sorted({r[field] for r in rows})
            }
            for field in ("category", "difficulty", "type", "expected")
        },
    }

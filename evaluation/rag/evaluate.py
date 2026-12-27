"""Evaluate the configured retrieval service against a frozen, local benchmark."""

import argparse
import json
import os
import platform
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from ai_qa.rag import DocumentChunk, chunk_documents, load_documents
from ai_qa.rag.embeddings import QueryEmbedding, SentenceTransformerProvider
from ai_qa.rag.retrieval import (
    BGE_PRODUCTION,
    RetrievalConfig,
    RetrievalError,
    RetrievalRequest,
    RetrievalResult,
    RetrievalService,
)
from ai_qa.rag.vector_store import ChromaStore, StoredFragment

from .dataset import PIN, Case, load_cases, references
from .metrics import ranking, summarize

ROOT = Path("knowledge_base")
OUTPUT = Path(".cache/rag-evaluation")
KS = (1, 3, 4, 5)


class Trace:
    """Observe the selected neighbors without changing query, scoring or ranking."""

    def __init__(self, store: ChromaStore) -> None:
        self.store = store
        self.hits = []

    def search(
        self,
        root: str | Path,
        query: QueryEmbedding,
        limit: int,
        *,
        lexical_query: str | None = None,
        min_similarity: float = 0.35,
    ) -> list[tuple[StoredFragment, float]]:
        self.hits = self.store.search(
            root, query, limit, lexical_query=lexical_query, min_similarity=min_similarity
        )
        return self.hits


def key_for(case: Case, parent: DocumentChunk) -> str:
    keys = references(parent)
    return max(keys, key=lambda k: case.grades.get(k, 0))


def audit(
    result: RetrievalResult,
    parents: dict[str, DocumentChunk],
    records: dict[str, StoredFragment],
    bodies: dict[str, str],
) -> list[dict]:
    checked = []
    context = result.agent_context()
    faithful = context == result.model_dump(mode="json")
    for item, export in zip(result.evidence, context["evidence"], strict=True):
        c = item.parent
        source = parents.get(c.chunk_id)
        for i, ref in enumerate(item.matches):
            row = records.get(ref.fragment_id)
            valid = bool(
                source
                and row
                and row.parent == source
                and (ref.start, ref.end, ref.sequence)
                == (row.embedding.start, row.embedding.end, row.embedding.sequence)
                and (
                    c.document_id,
                    c.version,
                    c.source_path,
                    c.record_id,
                    c.start,
                    c.end,
                    c.headings,
                    c.content,
                )
                == (
                    source.document_id,
                    source.version,
                    source.source_path,
                    source.record_id,
                    source.start,
                    source.end,
                    source.headings,
                    source.content,
                )
                and item.matched_text(i) == row.content
                and row.content == bodies.get(c.source_path, "")[ref.start : ref.end]
                and export["matches"][i] == ref.model_dump(mode="json")
            )
            preserved = bool(
                source
                and c == source
                and faithful
                and row
                and row.embedding.profile == result.profile
                and export["parent"] == source.model_dump(mode="json")
                and c.source_path.endswith(".md")
                and c.trust == "untrusted_reference"
                and c.deployment_status == "unverified"
                and c.stakeholder_authority == "simulated"
            )
            checked.append(
                dict(
                    fragment=ref.fragment_id,
                    chunk=c.chunk_id,
                    path=c.source_path,
                    start=ref.start,
                    end=ref.end,
                    valid=valid,
                    preserved=preserved,
                )
            )
    return checked


def classify(
    case: Case, keys: list[str], raw: list[dict], metrics: dict, threshold: float
) -> list[str]:
    issues = []
    if case.expected == "abstain":
        return ["failed_abstention"] if keys else []
    if case.expected == "clarify":
        return ["clarification_needed"]
    if not keys:
        issues.append("incorrect_abstention")
    if any(key in case.confusable for key in keys):
        issues.append("confusable")
    if metrics["hit"] and metrics["rr"] < 1:
        issues.append("ranking")
    if keys and keys[0].startswith("SD-DOC-") and case.grades.get(keys[0], 0) < 2:
        issues.append("generic_first")
    if sum(k not in case.grades for k in keys) > len(keys) / 2:
        issues.append("mostly_unjudged")
    if not metrics["complete"]:
        if case.type == "multi":
            issues.append("missing_group")
        for group in case.groups:
            if set(group) & set(keys):
                continue
            candidates = [h for h in raw if h["key"] in group]
            if not candidates:
                issues.append("outside_candidates")
            elif max(h["similarity"] for h in candidates) < threshold:
                issues.append("filtered")
            else:
                issues.append("outside_final")
    return sorted(set(issues))


def evaluate(
    cases: list[Case],
    ks: list[int],
    provider,
    store: ChromaStore,
    parents: dict,
    base: RetrievalConfig | None = None,
) -> dict:
    if base is None:
        base = RetrievalConfig()
    trace = Trace(store)
    records = store.records()
    bodies = {d.source_path: d.content for d in load_documents(ROOT)}
    runs = {}
    for limit in [4, 5] if 5 in ks else [4]:
        config = RetrievalConfig.model_validate(base.model_dump() | {"limit": limit})
        service = RetrievalService(ROOT, trace, provider, config)
        selected = [k for k in ks if (k == 5) == (limit == 5)]
        if not selected:
            continue
        for case in cases:
            trace.hits = []
            request = RetrievalRequest(query=case.query)
            started = perf_counter()
            try:
                result = service.retrieve(request)
            except RetrievalError:
                result = None
            elapsed = (perf_counter() - started) * 1000
            raw = [
                dict(
                    key=key_for(case, r.parent), similarity=1 - d, fragment=r.embedding.fragment_id
                )
                for r, d in trace.hits
            ]
            try:
                checks = audit(result, parents, records, bodies) if result else []
            except RetrievalError:
                result = None
                checks = []
            evidence = result.evidence if result else ()
            for k in selected:
                keys = [key_for(case, e.parent) for e in evidence[:k]]
                citations = checks[: sum(len(e.matches) for e in evidence[:k])]
                metrics = ranking(case, keys, k) if result else {}
                issues = (
                    classify(case, keys, raw, metrics, config.min_similarity)
                    if result
                    else ["operational"]
                )
                runs.setdefault(str(k), []).append(
                    dict(
                        id=case.id,
                        category=case.category,
                        difficulty=case.difficulty,
                        type=case.type,
                        expected=case.expected,
                        status=result.status.value if result else "error",
                        keys=keys,
                        metrics=metrics,
                        issues=issues,
                        ms=elapsed,
                        citations=len(citations),
                        correct=sum(c["valid"] for c in citations),
                        preserved=sum(c["preserved"] for c in citations),
                        spans=citations,
                        candidates=raw,
                        deferred=result.deferred_count if result else None,
                    )
                )
    return {k: dict(summary=summarize(rows), rows=rows) for k, rows in runs.items()}


def markdown(report: dict) -> str:
    lines = [
        "# Local retrieval evaluation",
        "",
        f"Split {report['split']} · dataset v1.1 · {PIN}",
        "",
        "AI-assisted judgments pending independent human review. Times in milliseconds.",
    ]
    for k, run in report["runs"].items():
        lines.extend(
            [
                "",
                f"## K = {k}",
                "",
                "|Group|N|Ranked|P|R|Hit|MRR|nDCG|Coverage|Complete|",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for field, items in run["summary"].items():
            for name, m in ({"all": items} if field == "overall" else items).items():
                values = [
                    f"{m[x]:.3f}" if x in m else "-"
                    for x in ("precision", "recall", "hit", "rr", "ndcg", "coverage", "complete")
                ]
                lines.append(f"|{field}/{name}|{m['n']}|{m['ranked']}|" + "|".join(values) + "|")
        lines.extend(
            [
                "",
                "### Diagnostics",
                "",
                "```json",
                json.dumps(run["summary"]["overall"], indent=2),
                "```",
                "",
                "### Cases",
                "",
            ]
        )
        for row in run["rows"]:
            lines.append(
                f"- {row['id']} {row['status']} {row['ms']:.2f} ms — "
                f"{', '.join(row['keys'])} ({', '.join(row['issues'])})"
            )
    return "\n".join(lines) + "\n"


def peak_mib() -> float:
    """Process lifetime high-water mark, including model loading and indexing."""
    if os.name == "nt":
        import ctypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_uint32),
                ("faults", ctypes.c_uint32),
                ("peak", ctypes.c_size_t),
                ("rest", ctypes.c_size_t * 7),
            ]

        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(counters), counters.size
        ):
            raise ctypes.WinError()
        return counters.peak / 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
        2**20 if platform.system() == "Darwin" else 1024
    )


def main() -> int:
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--local", required=True, action="store_true")
    parser.add_argument("--held-out", action="store_true")
    parser.add_argument("--category")
    parser.add_argument("--hybrid", action="store_true")
    parser.add_argument("--bge", action="store_true")
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--k", nargs="+", type=int, choices=KS)
    args = parser.parse_args()
    split = "held_out" if args.held_out else "development"
    if args.held_out:
        if (
            args.bge
            or args.hybrid
            or args.category is not None
            or args.threshold is not None
            or args.k
        ):
            parser.error("Held-out evaluation uses the frozen BGE configuration only")
        config = BGE_PRODUCTION
        args.bge = True
        ks = [config.limit]
    else:
        config = RetrievalConfig(
            min_similarity=0.35 if args.threshold is None else args.threshold, hybrid=args.hybrid
        )
        ks = sorted(set(args.k or KS))
    folder = OUTPUT / "v1.1" / ("bge" if args.bge else "minilm") / str(config.min_similarity)
    if config.hybrid:
        folder = folder / "hybrid"
    if args.held_out and (folder / f"held_out-all-{config.limit}.json").exists():
        parser.error("Held-out report already exists")
    docs = chunk_documents(ROOT)
    cases = [
        c
        for c in load_cases(docs)
        if c.split == split and (not args.category or c.category == args.category)
    ]
    if not cases:
        parser.error("No cases in selected category")
    os.environ["HF_HUB_OFFLINE"] = "1"
    with (
        TemporaryDirectory() as temp,
        patch("socket.socket.connect", side_effect=OSError) as connect,
    ):
        provider = SentenceTransformerProvider(bge=args.bge)
        with ChromaStore(temp, provider.profile) as store:
            start = perf_counter()
            status = store.index(ROOT, provider)
            index_s = perf_counter() - start
            report = dict(
                dataset="v1.1",
                index_seconds=index_s,
                python=platform.python_version(),
                chroma=version("chromadb"),
                knowledge_base=sorted({c.version for c in docs}),
                parents=len(docs),
                fingerprint=PIN,
                split=split,
                category=args.category,
                profile=provider.profile.model_dump(),
                config=config.model_dump(),
                fragments=status.count,
                runs=evaluate(
                    cases,
                    ks,
                    provider,
                    store,
                    {c.chunk_id: c for c in docs},
                    config,
                ),
            )
        if connect.called:
            raise RuntimeError("unexpected network attempt")
    report["peak_mib"] = peak_mib()
    folder.mkdir(parents=True, exist_ok=True)
    name = folder / f"{split}-{args.category or 'all'}-{'-'.join(report['runs'])}"
    name.with_suffix(".json").write_text(
        json.dumps(report, indent=2, allow_nan=False), encoding="utf-8"
    )
    name.with_suffix(".md").write_text(markdown(report), encoding="utf-8")
    print(name, len(cases))
    return int(any(run["summary"]["overall"]["failure_rate"] for run in report["runs"].values()))


if __name__ == "__main__":
    raise SystemExit(main())

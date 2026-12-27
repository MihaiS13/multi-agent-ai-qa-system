"""Opt-in local integration examples. Topic anchors are manual smoke hints only."""

import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from ai_qa.rag.embeddings import SentenceTransformerProvider
from ai_qa.rag.retrieval import RetrievalRequest, RetrievalService
from ai_qa.rag.vector_store import ChromaStore

CASES = [
    (
        "login",
        "Where should a shopper land after entering valid login credentials?",
        "AC-001 REQ-001 FS-001 WF-001",
    ),
    (
        "locked",
        "Can a locked out shopper get in with the right password?",
        "AC-005 REQ-002 FS-002 BR-001 WF-002",
    ),
    (
        "invalid",
        "How can a shopper recover after typing the wrong password?",
        "AC-004 REQ-002 FS-002 WF-002",
    ),
    (
        "sorting",
        "Can I list inventory from cheapest to most expensive?",
        "AC-011 REQ-007 FS-007 WF-004 BR-004",
    ),
    ("details", "What should I see when I click a product photo?", "AC-008 REQ-005 FS-005 WF-003"),
    (
        "cart",
        "How do I put two items in the cart and take one out?",
        "AC-015 REQ-008 REQ-010 FS-008 FS-010 WF-005 WF-006",
    ),
    (
        "checkout",
        "Which fields must the customer fill in before continuing checkout?",
        "AC-018 REQ-011 FS-011 BR-006 WF-007",
    ),
    (
        "price",
        "How is tax rounded when calculating the final amount to pay?",
        "AC-026 AC-027 BR-009 FS-015 REQ-015",
    ),
    (
        "complete",
        "How does the shopper know that the order went through?",
        "AC-028 REQ-016 FS-016 WF-009 BR-010",
    ),
    (
        "logout",
        "Can I still view inventory after signing out?",
        "AC-006 REQ-003 FS-003 BR-002 WF-001",
    ),
    ("ambiguous", "What should happen if I go back?", ""),
    ("unsupported", "Can I reserve a flight and choose a window seat?", ""),
]


def run(storage: Path) -> None:
    provider = SentenceTransformerProvider(bge=True)
    with ChromaStore(storage, provider.profile) as store:
        store.index("knowledge_base", provider)
        service = RetrievalService("knowledge_base", store, provider)
        print("Counts: candidates/qualifying/parents/deferred/returned. Scores: cosine similarity.")
        print("Anchor means an expected topic ID appeared. Review other results manually.")
        for label, text, expected in CASES:
            started = perf_counter()
            result = service.retrieve(RetrievalRequest(query=text))
            elapsed = perf_counter() - started
            result.agent_context()
            items = []
            anchored = False
            for item in result.evidence:
                c = item.parent
                anchored |= bool(c.record_id and c.record_id[3:] in expected.split())
                items.append(
                    f"{c.record_id or c.headings[-1]}@{c.source_path}"
                    f"[{c.start},{c.end})={item.matches[0].similarity:.3f}"
                )
                if not all(item.matched_text(i).strip() for i in range(len(item.matches))):
                    raise RuntimeError
            hint = "anchor" if anchored else "review"
            if not expected:
                hint = (
                    "ambiguous" if label == "ambiguous" else ("off-topic" if items else "abstained")
                )
            print(
                f"{label} {elapsed:.3f}s {result.status} {hint} "
                f"{result.candidate_count}/{result.qualifying_count}/{result.parent_count}/{result.deferred_count}/{len(items)}",
                *items,
            )
            if label in {"login", "price"} and result.evidence:
                print(result.profile.model_dump_json())
                print(result.evidence[0].model_dump_json())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true", required=True)
    parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        with (
            TemporaryDirectory() as temp,
            patch("socket.socket.connect", side_effect=OSError) as connect,
        ):
            run(Path(temp))
            if connect.called:
                raise RuntimeError
    except Exception as exc:
        print(f"Retrieval smoke failed ({type(exc).__name__})")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

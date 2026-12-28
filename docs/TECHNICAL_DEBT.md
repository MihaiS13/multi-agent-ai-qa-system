# Quality gate follow-up

| ID | Responsibility | Phase and completion evidence | Status |
|---|---|---|---|
| DG-001 | External source bytes | Knowledge maintenance verifies upstream bytes against source and asset pins | Open |
| DG-002 | Indexing and duplicate control | Step 6 repeat indexing retains 113 IDs. Real Chroma tests cover changed and removed documents, overlap and interrupted writes. | Resolved for local MVP |
| DG-003 | Retrieval provenance | Steps 7–8 preserve matched offsets, parent text, profile and provenance through structured context. Validate attribution during Knowledge Agent integration and summarization. | Retrieval handoff complete, agent propagation open |
| DG-004 | Credential integrity | Execution preparation detects password-only changes using protected evidence | Open |
| DG-005 | Execution authorization | Execution gate blocks unapproved and modified suites | Open |
| DG-006 | Live deployment | Approved browser exploration records reproducible UI evidence | Open |
| DG-007 | Token budgets | Step 5 local CPU smoke covered 108 chunks and 80 records with 113 fragments, maximum 236 of 256 tokens | Resolved for v1.1 |
| DG-008 | Collection compatibility | Step 6 rejects mismatches on open, ingestion and query preflight. Future retrieval must route through this check. | Resolved at storage boundary |
| DG-009 | MCP exploration scope | The scoped registry, route checks, fixed inputs and filtered observations passed offline checks and the full live smoke. Screenshots remain unavailable. | Resolved |
| DG-010 | Browser containment | Evaluate OS-level egress controls, pre-decode transport limits, resource quotas and cleanup under forced termination before handling less trusted servers or sites. | Open |

Phase 5 live smoke on Windows with Python 3.14.6 and Node 24.18.0 observed
empty, mismatched and locked login feedback, successful demo login, four
sort orders over six entries, Backpack detail access, cart addition and
removal, both cancellation routes, three missing checkout field errors,
review amounts, completion feedback and the login form after logout and Back.
These are representative observations. They do not establish tax accuracy,
all product variants, server-side session invalidation or durable workflow
evidence for DG-006. Recheck protocol and
snapshot compatibility on upgrades, especially the pinned prerelease engine.
The future workflow must supply the trusted exploration grant and retain
observation provenance without exposing raw page data.

At Quality Gate 2, review Linux CPU reproducibility, transitive dependency locking
and retrieval evaluation for subdivided records. Keep relevance testing separate
from numerical embedding validation.
Review bounded write batches, incremental integrity checks, process-wide
working directory isolation and Chroma's Python 3.16 deprecation warning
before scaling beyond the serialized local MVP.
Retain full-corpus freshness and overlap diversity review before scaling.

### Retrieval quality after Quality Gate 2

The Step 9 development run scored 60 evidence-seeking cases out of 70 at K=4.
Of these, 37 returned direct evidence and 31 covered every required group.
Only one of nine compound cases was complete. All 209 citations preserved
source spans and provenance. DG-003 remains open for agent propagation.

### Phase 3 closure and follow-up

Phase 3 is complete. The independent gate verdict was **APPROVED WITH DEFERRED ITEMS**.
The hybrid candidate overflow is fixed. A regression with two disjoint lists
of two candidates now returns the first two fused IDs in deterministic order.
The original hybrid reports predate this fix. They remain historical evidence
and do not measure corrected hybrid quality.

The corrected v1.1 development comparison selected BGE semantic search at
0.53, 16 candidates and four results before held-out measurement. Complete
coverage was 44/60 versus 42/60 with BM25 and RRF. At 0.55 the respective
counts were 41 and 39. At 0.53 fusion reduced missing candidate cases from
five to two but increased cases with qualifying evidence outside the final
four from twelve to fifteen. Keep hybrid optional. The lexical scan is suitable
for the small local corpus. Reassess cost before scaling.

The single frozen held-out run covered all groups on 17/26 scored queries
and 0/4 multi-part queries. Only 1/3 expected abstentions succeeded. All
112 fragment citations passed structural and provenance checks. One deployment
limitation case succeeded, too few to establish dependable coverage.

- The future Knowledge Agent owns bounded compound-query decomposition,
  per-part evidence checks, conflict detection and reporting unresolved parts.
  Preserve each supporting citation through aggregation (DG-003).
- During AG-003 implementation, evaluate optional hybrid fallback only for
  parts with insufficient semantic support. Compare against semantic-only
  retrieval on fresh cases, including unsupported requests, before adopting it.
- Candidate presence does not authorize answers or prove deployment behavior.
  Require explicit support and preserve uncertainty on unsupported requests.
- Independently adjudicate AI-assisted judgments. Keep the v1.1 held-out
  report as historical evidence. Use fresh independent cases for future
  confirmation and keep smoke examples separate.

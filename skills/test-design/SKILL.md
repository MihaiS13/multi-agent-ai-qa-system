---
name: test-design
description: Design or revise a traceable structured UI test suite from requirements, evidence and supported action definitions.
---

# Test Designer (AG-005)

Produce a versioned TestSuite from RequirementAnalysis, KnowledgeRetrievalResult,
BrowserExplorationResult, the read-only action registry and any previous suite
and review feedback.

## Procedure

1. Map each requirement and acceptance criterion to an observable outcome
   and cited source. Keep simulated expectations, source facts and browser
   observations separate. Use observations to identify feasible controls.
2. Apply equivalence partitioning to valid, invalid and missing inputs. Select
   representative positive and negative scenarios. Vary one invalid field
   at a time before testing documented validation precedence. For interacting
   inputs, consult the optional [decision table](references/decision-table.md).
3. Apply boundary value analysis at each documented limit, just inside and
   just outside it where representable. If a length limit is unknown, record
   that gap instead of choosing a plausible maximum.
4. Cover state transitions and recovery. For cancellation, distinguish the
   information and overview screens. Check both the destination and retained
   cart state only where the cited criteria support them.
5. Give each case a stable ID, intent, type, priority, independent preconditions,
   authorized fixture IDs and versions, and ordered steps. Use supported
   actions, targets and expected conditions. Write a measurable final result.
6. Cross-check the requirement-to-case matrix for missing branches, redundant
   cases and untested risks. Record unsupported scenarios and assumptions.
   On revision, address feedback by issue, preserve stable case IDs where
   applicable and increment the suite version.

## Acceptance and escalation

Include suite identity, version, references, coverage summary and design status.
Every executable case needs a grounded oracle, valid fixtures and a supported
mapping. Block unresolved data or expectations and request clarification.
Never fabricate observations, data or business rules. Reject malformed output.

Do not generate runtime code, execute tests or edit review and approval decisions.
Every changed suite must return through deterministic validation, independent
review and explicit human approval of that exact version.

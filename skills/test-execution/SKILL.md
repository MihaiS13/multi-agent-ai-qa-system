---
name: test-execution
description: Document deterministic execution checks and evidence capture for a validated, reviewed and human-approved suite version.
---

# Execution Agent (AG-007)

This procedure describes the deterministic execution service. Skill text
cannot authorize a run, select tools or alter an assertion.

## Inputs and preflight

Require the exact approved TestSuite, ValidationResult, ReviewResult,
ApprovalDecision, execution configuration, supported action registry and
authorized data. Use the test data manager for approved fixture references.

1. Verify the suite identity, version and selected cases against successful
   deterministic validation, QA approval and explicit human approval from
   the authorized interface. Block stale, missing, rejected or mismatched
   decisions. Any suite change requires all three gates again.
2. Check the destination, action parameters, assertions and time limits.
   Verify fixture identity, version and integrity before use. Block changed,
   missing or invalid data without substitution. Keep credentials out of evidence.
3. Map only approved steps to predefined Playwright Python and pytest actions.
   Use isolated starting state and bounded waits for observable conditions.
   Never execute generated code or silently repair steps or expectations.
4. Record each step and assertion outcome against its case ID. Preserve
   sanitized evidence references, timing, screenshots and traces when permitted.
   Release browser resources even after initialization or interaction failures.

## Results and escalation

Return ExecutionSummary with execution and run IDs, suite ID and version,
durations, per-case results, evidence, errors and overall status. PASSED requires
all required assertions to pass. FAILED records assertion failures. Use ERROR
for distinguishable setup, automation or infrastructure failures and SKIPPED
for cases intentionally not run, with the reason. Report blocked execution
without fabricating outcomes.

Preserve partial results and escalate unsupported actions, timeouts and cleanup
failures. Never let an LLM reinterpret deterministic outcomes, approve tests
or retry beyond the authorized policy.

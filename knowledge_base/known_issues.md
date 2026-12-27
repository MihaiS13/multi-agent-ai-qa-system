---
{
  "document_id": "SD-DOC-ISSUES",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "verification_gap",
  "verification_status": "open",
  "source_refs": [
    "SD-DOC-REQ",
    "SD-DOC-AC"
  ],
  "section_overrides": {
    "Assumptions and boundaries": {
      "evidence_class": "assumption",
      "verification_status": "unverified"
    },
    "Defect classification": {
      "evidence_class": "project_guidance",
      "verification_status": "proposed"
    }
  }
}
---

# SauceDemo | Known issues and verification gaps

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

## Confirmed defects

No confirmed SauceDemo defect is recorded in this baseline. This does not establish that the application is defect-free. No browser exploration was performed for this version.

## Observations

There are no dated live observations. Public sample source, fixture names and simulated acceptance criteria cannot substitute for a reproducible UI result. A future observation needs the affected product ID or account ID, build or observation date, starting state, steps, actual outcome and sanitized evidence.

## Open verification questions

| ID | Status and affected scope | Evidence or decision needed |
|---|---|---|
| SD-GAP-01 | Deployment unverified · SD-REQ-001, SD-REQ-002, SD-REQ-004 | Compare the published account roles and six fixture products with the deployment during an approved UI check. Record differences separately from expectations. |
| SD-GAP-02 | Expected behavior unspecified · SD-REQ-010, SD-REQ-011 | Removing the last line is covered. Whether Checkout should be blocked for an empty cart needs a stakeholder decision. |
| SD-GAP-03 | Input policy unspecified · SD-REQ-012 | Empty fields are covered. Whitespace-only values, maximum lengths and postal format restrictions require clarification before assigning expected outcomes. |
| SD-GAP-04 | Persistence unspecified · SD-REQ-003, SD-REQ-009 | Cross-session cart retention and cross-tab synchronization have no acceptance criteria. Same-session navigation remains in scope. |
| SD-GAP-05 | Calculation baseline unverified · SD-REQ-015 | Confirm the displayed currency convention, tax rate and rounding against approved examples. Source code alone cannot establish the deployed calculation. |
| SD-GAP-06 | Navigation unverified · SD-REQ-003, SD-REQ-013 | Confirm protected-page behavior after logout and the destination of each cancel action in the deployed UI. |
| SD-GAP-07 | Image identity and loading unverified · SD-REQ-004, SD-FS-004, SD-AC-007 | Compare deployed descriptions with the pinned text. Establish the build mapping for all six assets and separately verify each visible image loads and decodes. |

## Assumptions and boundaries

The simulated baseline assumes a stable standard-user catalog during one run and uses the public sample prices as comparison values. It assumes the synthetic SD-DATA-01 example is acceptable. These assumptions require verification. The two public user fixtures do not establish expected behavior for other demo personas.

## Defect classification

A reproducible deviation from a numbered criterion is a candidate for investigation. Confirmation requires review of the test preconditions, fixture version, evidence and applicable stakeholder expectation. A missing requirement remains an open question. Changes to expectations require a documented decision independent of the failing result.

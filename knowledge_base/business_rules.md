---
{
  "document_id": "SD-DOC-BR",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "simulated_rule",
  "verification_status": "unverified",
  "source_refs": [
    "SD-DOC-OV"
  ],
  "section_overrides": {
    "SD-BR-009": {
      "source_refs": [
        "SD-DOC-OV",
        "orderCalculations"
      ]
    }
  }
}
---

# SauceDemo | Business rules

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

Baseline account: SD-USER-01 unless a sign-in scenario specifies otherwise. The [overview](product_overview.md) defines scope, status and fixture identifiers.

## SD-BR-001 — Account eligibility

The standard demo pair is eligible for shopping. A locked account remains ineligible even with the published password. An empty field or mismatched pair cannot establish a session.

Related requirements SD-REQ-001, SD-REQ-002 · Workflows SD-WF-001, SD-WF-002

## SD-BR-002 — Session boundary

Logout ends access under the current identity. The next protected inventory visit requires a new successful sign-in. Cart persistence across sign-ins is unspecified.

Related requirements SD-REQ-003 · Workflows SD-WF-001

## SD-BR-003 — Product identity

A fixture ID denotes one product across views. For this catalog, the exact displayed name maps a UI row to that ID. A change of position or a shared price never changes identity.

Related requirements SD-REQ-004, SD-REQ-005 · Workflows SD-WF-003

## SD-BR-004 — Ordering invariants

Sorting permutes the existing product set. Name comparisons use the fixture’s English names. Price comparisons use numeric amounts. Ties may appear in any order. Sorting cannot change the shopper’s selections.

Related requirements SD-REQ-006, SD-REQ-007 · Workflows SD-WF-004

## SD-BR-005 — Unit selection

In the standard shopping flow each selected product represents one unit. Distinct products at the same price count separately. The positive cart count equals the number of selected products.

Related requirements SD-REQ-008, SD-REQ-009, SD-REQ-010 · Workflows SD-WF-005, SD-WF-006

## SD-BR-006 — Information completeness

First name, last name and postal code are required in that order. The first empty field determines the initial validation message. Empty means zero characters. Whitespace handling is unresolved.

Related requirements SD-REQ-011, SD-REQ-012 · Workflows SD-WF-007

## SD-BR-007 — Cancellation boundary

Cancellation abandons only the current checkout attempt. The original cart remains available in the same session. Entered form values after cancellation are unspecified.

Related requirements SD-REQ-013 · Workflows SD-WF-008

## SD-BR-008 — Order membership

The review set is the cart as submitted, with unchanged unit prices and quantities. A new review after a cart edit uses the revised cart.

Related requirements SD-REQ-014 · Workflows SD-WF-009

## SD-BR-009 — Monetary reconciliation

For the standard fixture, subtotal is the sum of quantity times unit price. Calculate tax once at 8% of the subtotal, rounded to the nearest cent. Total equals subtotal plus rounded tax. This project rule follows the sample [order calculation](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/orderCalculations.js). It makes no claim about real taxes.

Related requirements SD-REQ-015 · Workflows SD-WF-009

## SD-BR-010 — Completion boundary

Only Finish commits the simulated order in the scoped journey. Completion clears the selected items. Confirmation establishes a UI outcome only, with no inference about payment or shipment.

Related requirements SD-REQ-016 · Workflows SD-WF-009

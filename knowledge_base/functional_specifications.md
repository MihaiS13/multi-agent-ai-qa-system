---
{
  "document_id": "SD-DOC-FS",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "simulated_specification",
  "verification_status": "unverified",
  "source_refs": [
    "SD-DOC-REQ",
    "SD-DOC-BR"
  ],
  "section_overrides": {}
}
---

# SauceDemo | Functional specifications

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

Baseline account: SD-USER-01 unless a sign-in scenario specifies otherwise. The [overview](product_overview.md) defines scope, status and fixture identifiers.

## SD-FS-001 — Sign in with the standard account

Submitting the public standard pair opens the products view. The inventory and shopping cart entry point identify the signed-in state.

Requirement SD-REQ-001 · Rule SD-BR-001 · Workflow SD-WF-001 · Criteria SD-AC-001

## SD-FS-002 — Reject unsuccessful sign-in

The login form remains available for correction. Missing fields are identified separately from a rejected credential pair or a locked account. SD-AC-002 through SD-AC-005 test error meaning. Exact wording is outside this simulated baseline.

Requirement SD-REQ-002 · Rule SD-BR-001 · Workflow SD-WF-002 · Criteria SD-AC-002, SD-AC-003, SD-AC-004, SD-AC-005

## SD-FS-003 — End the shopping session

The signed-in menu offers Logout. Revisiting the inventory after logout requires authentication again.

Requirement SD-REQ-003 · Rule SD-BR-002 · Workflow SD-WF-001 · Criteria SD-AC-006

## SD-FS-004 — Browse the catalog

Match the card by exact product name. Compare its description after collapsing whitespace and trimming both texts, preserving case and punctuation. Compare price in cents. The visible card image must correspond to the fixture’s image_asset_id and load successfully. A filename alone cannot establish rendering. The card must offer a cart action for that product.

Requirement SD-REQ-004 · Rule SD-BR-003 · Workflow SD-WF-003 · Criteria SD-AC-007

## SD-FS-005 — Inspect a product

The name and image on a card lead to the same item. Back to products restores the catalog without a cart edit.

Requirement SD-REQ-005 · Rule SD-BR-003 · Workflow SD-WF-003 · Criteria SD-AC-008, SD-AC-009

## SD-FS-006 — Sort product names

The two name choices use displayed names as their sort keys. A new choice replaces the preceding order.

Requirement SD-REQ-006 · Rule SD-BR-004 · Workflow SD-WF-004 · Criteria SD-AC-010

## SD-FS-007 — Sort product prices

Ascending and descending price choices compare amounts in cents. Equal prices form a group with no prescribed internal order.

Requirement SD-REQ-007 · Rule SD-BR-004 · Workflow SD-WF-004 · Criteria SD-AC-011

## SD-FS-008 — Add products to the cart

The selected product offers removal after addition. The same product reflects that selection in the other view. Other products remain independently selectable.

Requirement SD-REQ-008 · Rule SD-BR-005 · Workflow SD-WF-005 · Criteria SD-AC-012, SD-AC-013

## SD-FS-009 — Review cart contents

The cart opens from the shopping view. Continue Shopping returns to inventory. Reopening the cart without edits retains the same lines.

Requirement SD-REQ-009 · Rule SD-BR-005 · Workflow SD-WF-005 · Criteria SD-AC-014

## SD-FS-010 — Remove selected products

Removal is available for selected products on the inventory, detail and cart views. Removed products become available to add again.

Requirement SD-REQ-010 · Rule SD-BR-005 · Workflow SD-WF-006 · Criteria SD-AC-015, SD-AC-016

## SD-FS-011 — Enter checkout information

Checkout opens the information form. Selecting Continue with the complete SD-DATA-01 example advances to review without completing the order.

Requirement SD-REQ-011 · Rule SD-BR-006 · Workflow SD-WF-007 · Criteria SD-AC-017, SD-AC-018

## SD-FS-012 — Recover from missing checkout information

Continue evaluates required values in field order. An error keeps the information view active and the cart intact. A corrected submission rechecks all fields.

Requirement SD-REQ-012 · Rule SD-BR-006 · Workflow SD-WF-007 · Criteria SD-AC-019, SD-AC-020, SD-AC-021, SD-AC-022

## SD-FS-013 — Cancel checkout

Cancel on information returns to the cart. Cancel on overview returns to inventory, from which the cart can be reopened.

Requirement SD-REQ-013 · Rule SD-BR-007 · Workflow SD-WF-008 · Criteria SD-AC-023, SD-AC-024

## SD-FS-014 — Review order lines

A shopper can compare the overview against the cart captured before checkout. No extra or missing lines are permitted.

Requirement SD-REQ-014 · Rule SD-BR-008 · Workflow SD-WF-009 · Criteria SD-AC-025

## SD-FS-015 — Reconcile order amounts

The summary presents three distinct amounts. Compare displayed values numerically, independently of currency symbols and trailing zeros.

Requirement SD-REQ-015 · Rule SD-BR-009 · Workflow SD-WF-009 · Criteria SD-AC-026, SD-AC-027

## SD-FS-016 — Complete an order

Finish transitions from overview to a completion view. Back Home returns to inventory where the shopper can inspect the cleared cart.

Requirement SD-REQ-016 · Rule SD-BR-010 · Workflow SD-WF-009 · Criteria SD-AC-028, SD-AC-029

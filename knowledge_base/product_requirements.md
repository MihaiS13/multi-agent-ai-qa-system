---
{
  "document_id": "SD-DOC-REQ",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "simulated_requirement",
  "verification_status": "unverified",
  "source_refs": [
    "docs/PROJECT_PLAN.md",
    "SD-DOC-OV"
  ],
  "section_overrides": {}
}
---

# SauceDemo | Product requirements

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

Baseline account: SD-USER-01 unless a sign-in scenario specifies otherwise. The [overview](product_overview.md) defines scope, status and fixture identifiers.

## SD-REQ-001 — Sign in with the standard account

A shopper with valid standard demo credentials shall reach the inventory on one login submission.

Specification SD-FS-001 · Rule SD-BR-001 · Workflow SD-WF-001 · Criteria SD-AC-001

## SD-REQ-002 — Reject unsuccessful sign-in

A failed submission shall keep inventory inaccessible and show a visible explanation without echoing the submitted password.

Specification SD-FS-002 · Rule SD-BR-001 · Workflow SD-WF-002 · Criteria SD-AC-002, SD-AC-003, SD-AC-004, SD-AC-005

## SD-REQ-003 — End the shopping session

Logout shall return the signed-in shopper to login and prevent reuse of that session for inventory access.

Specification SD-FS-003 · Rule SD-BR-002 · Workflow SD-WF-001 · Criteria SD-AC-006

## SD-REQ-004 — Browse the catalog

The inventory shall show exactly one card per reference product with its matching name, description, price and successfully displayed product image, plus a cart action.

Specification SD-FS-004 · Rule SD-BR-003 · Workflow SD-WF-003 · Criteria SD-AC-007

## SD-REQ-005 — Inspect a product

Opening a product shall show the selected name, description and price and allow a return to the catalog.

Specification SD-FS-005 · Rule SD-BR-003 · Workflow SD-WF-003 · Criteria SD-AC-008, SD-AC-009

## SD-REQ-006 — Sort product names

The shopper shall be able to order the inventory alphabetically in either direction without losing or duplicating products.

Specification SD-FS-006 · Rule SD-BR-004 · Workflow SD-WF-004 · Criteria SD-AC-010

## SD-REQ-007 — Sort product prices

Both price sort directions shall order products by numeric price while retaining each product once.

Specification SD-FS-007 · Rule SD-BR-004 · Workflow SD-WF-004 · Criteria SD-AC-011

## SD-REQ-008 — Add products to the cart

Adding a product from inventory or details shall create one matching cart line and update the visible count.

Specification SD-FS-008 · Rule SD-BR-005 · Workflow SD-WF-005 · Criteria SD-AC-012, SD-AC-013

## SD-REQ-009 — Review cart contents

The cart shall show each selected product’s name, unit price and quantity and preserve selections during continued shopping.

Specification SD-FS-009 · Rule SD-BR-005 · Workflow SD-WF-005 · Criteria SD-AC-014

## SD-REQ-010 — Remove selected products

Removing a product shall remove only that line and reduce the cart count by one, including removal of the final item.

Specification SD-FS-010 · Rule SD-BR-005 · Workflow SD-WF-006 · Criteria SD-AC-015, SD-AC-016

## SD-REQ-011 — Enter checkout information

Checkout from a populated cart shall collect first name, last name and postal code before displaying the order overview.

Specification SD-FS-011 · Rule SD-BR-006 · Workflow SD-WF-007 · Criteria SD-AC-017, SD-AC-018

## SD-REQ-012 — Recover from missing checkout information

An incomplete checkout form shall block progression and identify the first missing field. Supplying all required values from the valid example shall permit review.

Specification SD-FS-012 · Rule SD-BR-006 · Workflow SD-WF-007 · Criteria SD-AC-019, SD-AC-020, SD-AC-021, SD-AC-022

## SD-REQ-013 — Cancel checkout

Cancellation from either checkout step shall leave the selected products available without completing the order.

Specification SD-FS-013 · Rule SD-BR-007 · Workflow SD-WF-008 · Criteria SD-AC-023, SD-AC-024

## SD-REQ-014 — Review order lines

Before completion the overview shall show exactly the cart’s products, quantities and unit prices.

Specification SD-FS-014 · Rule SD-BR-008 · Workflow SD-WF-009 · Criteria SD-AC-025

## SD-REQ-015 — Reconcile order amounts

The overview shall show item subtotal, tax and total that reconcile to the selected lines to the cent.

Specification SD-FS-015 · Rule SD-BR-009 · Workflow SD-WF-009 · Criteria SD-AC-026, SD-AC-027

## SD-REQ-016 — Complete an order

Finishing a reviewed order shall display confirmation and leave the cart empty for subsequent shopping.

Specification SD-FS-016 · Rule SD-BR-010 · Workflow SD-WF-009 · Criteria SD-AC-028, SD-AC-029

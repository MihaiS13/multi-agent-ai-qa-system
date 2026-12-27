---
{
  "document_id": "SD-DOC-AC",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "simulated_criterion",
  "verification_status": "unverified",
  "source_refs": [
    "SD-DOC-REQ",
    "SD-DOC-FS",
    "SD-DOC-BR"
  ],
  "section_overrides": {
    "SD-AC-007": {
      "source_refs": [
        "SD-DOC-REQ",
        "SD-DOC-FS",
        "SD-DOC-BR",
        "SD-DOC-PRODUCTS",
        "InventoryData"
      ]
    }
  }
}
---

# SauceDemo | Acceptance criteria

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

Baseline account: SD-USER-01 unless a sign-in scenario specifies otherwise. The [overview](product_overview.md) defines scope, status and fixture identifiers.

## SD-AC-001 — Standard sign-in

- **Given** a signed-out shopper on the login page with SD-USER-01
- **When** the matching credentials are submitted once
- **Then** the inventory and cart entry point are visible and the login form is absent.

Requirement SD-REQ-001 · Specification SD-FS-001 · Rule SD-BR-001 · Workflow SD-WF-001

## SD-AC-002 — Missing username

- **Given** a signed-out shopper leaves the username empty and enters the valid password from SD-USER-01
- **When** the shopper submits the form
- **Then** a visible error says a username is required. The login form remains, the password is absent from the message and no inventory appears.

Requirement SD-REQ-002 · Specification SD-FS-002 · Rule SD-BR-001 · Workflow SD-WF-002

## SD-AC-003 — Missing password

- **Given** a signed-out shopper enters the valid username from SD-USER-01 and leaves the password empty
- **When** the shopper submits the form
- **Then** a visible error says a password is required. The login form remains and no inventory appears.

Requirement SD-REQ-002 · Specification SD-FS-002 · Rule SD-BR-001 · Workflow SD-WF-002

## SD-AC-004 — Password mismatch and recovery

- **Given** a signed-out shopper enters the valid SD-USER-01 username and a nonempty invalid password different from its published password
- **When** the shopper submits the pair
- **Then** a visible error says the credential pair does not match an account. The message omits the password and the login view shows no inventory. Resubmitting the matching SD-USER-01 pair opens inventory.

Requirement SD-REQ-002 · Specification SD-FS-002 · Rule SD-BR-001 · Workflow SD-WF-002

## SD-AC-005 — Locked account

- **Given** a signed-out shopper enters the valid username and matching valid password for the locked demo account SD-USER-02
- **When** its matching credentials are submitted
- **Then** a visible error identifies an account lockout as the cause. Login remains visible, the password is absent from the message and no inventory appears.

Requirement SD-REQ-002 · Specification SD-FS-002 · Rule SD-BR-001 · Workflow SD-WF-002

## SD-AC-006 — Inventory access after logout

- **Given** a signed-in shopper at inventory
- **When** the shopper selects Logout and revisits the inventory location
- **Then** logout displays the login form and the subsequent visit requires authentication before any inventory cards are available.

Requirement SD-REQ-003 · Specification SD-FS-003 · Rule SD-BR-002 · Workflow SD-WF-001

## SD-AC-007 — Inventory card completeness

- **Given** a standard session and six validated [product records](test_data/products.json) from SD-PROD-01 through SD-PROD-06
- **When** inventory opens
- **Then** exactly six cards appear. Each fixture name occurs once with its matching description and price under SD-FS-004 and a cart control. For each visible image, verify its asset mapping separately from completed loading and positive natural dimensions. An unresolved asset mapping leaves the identity check unverified.

Requirement SD-REQ-004 · Specification SD-FS-004 · Rule SD-BR-003 · Workflow SD-WF-003

## SD-AC-008 — Name and image lead to the same details

- **Given** a recorded inventory card and cart contents
- **When** the shopper opens the card by name, returns and opens it by image
- **Then** both detail views match the recorded name, description and price.

Requirement SD-REQ-005 · Specification SD-FS-005 · Rule SD-BR-003 · Workflow SD-WF-003

## SD-AC-009 — Return from product details

- **Given** a product detail view
- **When** the shopper returns to products
- **Then** the same catalog members and cart contents are available.

Requirement SD-REQ-005 · Specification SD-FS-005 · Rule SD-BR-003 · Workflow SD-WF-003

## SD-AC-010 — Ascending and descending names

- **Given** the catalog and a recorded cart
- **When** the shopper selects ascending name order and then descending name order
- **Then** the first sequence is alphabetical and the second is its reverse, with unchanged items and cart at both steps.

Requirement SD-REQ-006 · Specification SD-FS-006 · Rule SD-BR-004 · Workflow SD-WF-004

## SD-AC-011 — Numeric ordering and equal prices

- **Given** the snapshot catalog including SD-PROD-02 and SD-PROD-04
- **When** the shopper selects low to high and then high to low
- **Then** prices are nondecreasing then nonincreasing, both tied products remain, and the catalog membership and cart are unchanged.

Requirement SD-REQ-007 · Specification SD-FS-007 · Rule SD-BR-004 · Workflow SD-WF-004

## SD-AC-012 — Inventory addition reflected on details

- **Given** an empty cart
- **When** the shopper adds SD-PROD-01 from inventory and opens its details
- **Then** the count is one, removal is available and the cart contains one matching line.

Requirement SD-REQ-008 · Specification SD-FS-008 · Rule SD-BR-005 · Workflow SD-WF-005

## SD-AC-013 — Add a second product from details

- **Given** SD-PROD-01 already selected
- **When** the shopper adds SD-PROD-05 from its detail view
- **Then** the count is two and the cart contains each selected product once.

Requirement SD-REQ-008 · Specification SD-FS-008 · Rule SD-BR-005 · Workflow SD-WF-005

## SD-AC-014 — Continue shopping without cart changes

- **Given** two distinct selected products with recorded prices
- **When** the shopper opens the cart, continues shopping and reopens it
- **Then** both cart views contain the same two names at the recorded prices with quantity one each.

Requirement SD-REQ-009 · Specification SD-FS-009 · Rule SD-BR-005 · Workflow SD-WF-005

## SD-AC-015 — Remove one of two lines

- **Given** two distinct products in the cart
- **When** one is removed on the cart view
- **Then** only the other line remains and the count is one.

Requirement SD-REQ-010 · Specification SD-FS-010 · Rule SD-BR-005 · Workflow SD-WF-006

## SD-AC-016 — Remove the final selection

- **Given** one selected product
- **When** the last product is removed from inventory or its details in separate runs
- **Then** the cart has no rows, no positive count appears and the product can be added again.

Requirement SD-REQ-010 · Specification SD-FS-010 · Rule SD-BR-005 · Workflow SD-WF-006

## SD-AC-017 — Open the information form

- **Given** a populated cart
- **When** the shopper selects Checkout
- **Then** the information view displays first name, last name and postal code fields without an order confirmation.

Requirement SD-REQ-011 · Specification SD-FS-011 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-018 — Continue with complete customer information

- **Given** the information form with the complete SD-DATA-01 example
- **When** the shopper selects Continue
- **Then** the order overview opens with the selected products and no completion confirmation.

Requirement SD-REQ-011 · Specification SD-FS-011 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-019 — First name omitted

- **Given** SD-DATA-01 with only first name empty
- **When** Continue is selected
- **Then** the form identifies first name and no overview appears.

Requirement SD-REQ-012 · Specification SD-FS-012 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-020 — Last name omitted

- **Given** SD-DATA-01 with only last name empty
- **When** Continue is selected
- **Then** the form identifies last name and no overview appears.

Requirement SD-REQ-012 · Specification SD-FS-012 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-021 — Postal code omitted

- **Given** SD-DATA-01 with only postal code empty
- **When** Continue is selected
- **Then** the form identifies postal code and no overview appears.

Requirement SD-REQ-012 · Specification SD-FS-012 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-022 — All fields empty followed by correction

- **Given** empty first name, last name and postal code fields on the checkout form
- **When** the shopper selects Continue, then supplies SD-DATA-01 and retries
- **Then** the first submission identifies the missing first name and blocks review. The corrected submission displays the overview with the original cart.

Requirement SD-REQ-012 · Specification SD-FS-012 · Rule SD-BR-006 · Workflow SD-WF-007

## SD-AC-023 — Cancel on the information form

- **Given** a recorded nonempty cart and the checkout information form
- **When** the shopper cancels
- **Then** the original cart is visible and no completion confirmation appears.

Requirement SD-REQ-013 · Specification SD-FS-013 · Rule SD-BR-007 · Workflow SD-WF-008

## SD-AC-024 — Cancel on the overview

- **Given** an order overview
- **When** the shopper cancels and reopens the cart from inventory
- **Then** no confirmation appears and the same lines remain.

Requirement SD-REQ-013 · Specification SD-FS-013 · Rule SD-BR-007 · Workflow SD-WF-008

## SD-AC-025 — Equal prices on distinct order lines

- **Given** two distinct equal-price products in the cart
- **When** the shopper reaches overview
- **Then** each original name occurs once with its original price and quantity and no other rows appear.

Requirement SD-REQ-014 · Specification SD-FS-014 · Rule SD-BR-008 · Workflow SD-WF-009

## SD-AC-026 — Single-item tax and total

- **Given** only SD-PROD-01 at its snapshot price
- **When** the shopper reaches overview
- **Then** subtotal is $9.99, tax is $0.80 and total is $10.79.

Requirement SD-REQ-015 · Specification SD-FS-015 · Rule SD-BR-009 · Workflow SD-WF-009

## SD-AC-027 — Two-item tax and total

- **Given** SD-PROD-01 and SD-PROD-05 at snapshot prices
- **When** the shopper reaches overview
- **Then** subtotal is $39.98, tax is $3.20 and total is $43.18.

Requirement SD-REQ-015 · Specification SD-FS-015 · Rule SD-BR-009 · Workflow SD-WF-009

## SD-AC-028 — Order confirmation

- **Given** a reviewed nonempty order
- **When** the shopper selects Finish once
- **Then** a visible order confirmation and a return-home control replace the overview.

Requirement SD-REQ-016 · Specification SD-FS-016 · Rule SD-BR-010 · Workflow SD-WF-009

## SD-AC-029 — Cart after returning home

- **Given** a confirmed order
- **When** the shopper returns home and opens the cart
- **Then** inventory is reachable, no positive cart count appears and no purchased rows remain.

Requirement SD-REQ-016 · Specification SD-FS-016 · Rule SD-BR-010 · Workflow SD-WF-009

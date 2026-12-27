---
{
  "document_id": "SD-DOC-WF",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "simulated_workflow",
  "verification_status": "unverified",
  "source_refs": [
    "SD-DOC-FS",
    "SD-DOC-BR"
  ],
  "section_overrides": {}
}
---

# SauceDemo | UI workflows

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

Baseline account: SD-USER-01 unless a sign-in scenario specifies otherwise. The [overview](product_overview.md) defines scope, status and fixture identifiers.

## SD-WF-001 — Sign in and end a session

**Starting state** Signed out with SD-USER-01 available.

**Path** Submit the standard pair → record the inventory location → open the menu → log out → revisit that location.

**Checkpoint** The shopper must authenticate again.

Related requirements SD-REQ-001, SD-REQ-003 · Rules SD-BR-001, SD-BR-002

## SD-WF-002 — Exercise rejected sign-ins

**Starting state** A separate signed-out session for each variation.

**Path** Submit one omitted field, a deliberately mismatched pair or SD-USER-02 → inspect the error → retry with SD-USER-01 in the mismatch case.

**Checkpoint** Only the corrected submission reaches inventory.

Related requirements SD-REQ-002 · Rules SD-BR-001

## SD-WF-003 — Compare inventory with details

**Starting state** A standard session with the product snapshot reconciled.

**Path** Record SD-PROD-01 on inventory → open by name → return → open by image → return again.

**Checkpoint** The same product is represented on each visit.

Related requirements SD-REQ-004, SD-REQ-005 · Rules SD-BR-003

## SD-WF-004 — Change sort order

**Starting state** A standard session with at least one selection and the two tied products available.

**Path** Record inventory and cart → apply both name choices → apply both price choices → inspect each sequence before the next change.

**Checkpoint** Compare by identity and key, permitting either order within a tie.

Related requirements SD-REQ-006, SD-REQ-007 · Rules SD-BR-004

## SD-WF-005 — Build and inspect a cart

**Starting state** A standard session with an empty cart.

**Path** Add SD-PROD-01 from inventory → open its details → return → add SD-PROD-05 from details → open cart → continue shopping → reopen cart.

**Checkpoint** The cart has two distinguishable lines.

Related requirements SD-REQ-008, SD-REQ-009 · Rules SD-BR-005

## SD-WF-006 — Remove products down to zero

**Starting state** A standard session containing SD-PROD-01 and SD-PROD-05.

**Path** Remove the first product in the cart → return to inventory → remove the remaining selection → inspect the empty cart. Repeat the last removal from details in a separate run.

**Checkpoint** Both products are available for selection again.

Related requirements SD-REQ-010 · Rules SD-BR-005

## SD-WF-007 — Correct checkout information

**Starting state** A standard session with at least one recorded cart line.

**Path** Begin checkout → submit one variation of SD-DATA-01 → inspect any field error → supply the complete example → continue. Run the complete example separately without a failed submission.

**Checkpoint** The valid submission reaches overview without finishing.

Related requirements SD-REQ-011, SD-REQ-012 · Rules SD-BR-006

## SD-WF-008 — Abandon checkout at either step

**Starting state** A standard session with a recorded nonempty cart.

**Path** Start checkout → cancel on the information form → compare cart → start again → supply SD-DATA-01 → continue → cancel on review → reopen cart.

**Checkpoint** Compare both resulting carts with the original.

Related requirements SD-REQ-013 · Rules SD-BR-007

## SD-WF-009 — Review and finish a simulated purchase

**Starting state** A standard session and a recorded nonempty cart. Separate runs cover one item, two different prices and the tied pair.

**Path** Supply SD-DATA-01 at checkout → continue → compare order lines and amounts → finish once → inspect confirmation → return home → open cart.

**Checkpoint** The purchase journey ends with an empty cart.

Related requirements SD-REQ-014, SD-REQ-015, SD-REQ-016 · Rules SD-BR-008, SD-BR-009, SD-BR-010

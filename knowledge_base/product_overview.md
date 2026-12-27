---
{
  "document_id": "SD-DOC-OV",
  "version": "1.1",
  "stakeholder_authority": "simulated",
  "trust": "untrusted_reference",
  "deployment_status": "unverified",
  "evidence_class": "project_guidance",
  "verification_status": "proposed",
  "source_refs": [
    "docs/PROJECT_PLAN.md"
  ],
  "section_overrides": {
    "Sources and fixtures": {
      "evidence_class": "source_inventory",
      "verification_status": "source_verified",
      "source_refs": [
        "InventoryData",
        "Constants",
        "orderCalculations",
        "Login",
        "Inventory",
        "InventoryItem",
        "Cart",
        "CheckOutStepOne",
        "CheckOutStepTwo",
        "Finish"
      ]
    }
  },
  "source_catalog": {
    "commit": "443de3baab509d1aab62c4f80d8792422622cda2",
    "retrieved_on": "2026-12-26",
    "files": {
      "InventoryData": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/InventoryData.js",
        "sha256": "5e3d7addcc15688fb5327675c75b2bed278e6f9ff432de05bc57c5642c773d47"
      },
      "Constants": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/Constants.js",
        "sha256": "d70326f892717234761a7a3c42f130060a57f6ef46d782a4d69c8be2016420ec"
      },
      "orderCalculations": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/orderCalculations.js",
        "sha256": "867bc06e8524dba6cbb69da9fcc145bb2f465c5778d4ec882b43ec1775203c27"
      },
      "Login": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Login.jsx",
        "sha256": "c13e53fbc46c7fb9daa6b4bdc49dff0f774803c8e8c8e3ce432f5f13abb98542"
      },
      "Inventory": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Inventory.jsx",
        "sha256": "59590d440a2739c30b91ebfb9d1de0b0d7ec527fbd4288f536e38ac48635b618"
      },
      "InventoryItem": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/InventoryItem.jsx",
        "sha256": "3ac7fefe4aadf730c6afc8f21fe8bab18d463d16b0f46f9a7c1af091ecab2953"
      },
      "Cart": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Cart.jsx",
        "sha256": "cb3306587c9bcebadb8cb0d64e6c3229664a81da7dc38c684182f39467859bb0"
      },
      "CheckOutStepOne": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/CheckOutStepOne.jsx",
        "sha256": "3d1e517ef159bdab7e251e4f9b587efd10a4e580d1c547d19204bada60ee46f7"
      },
      "CheckOutStepTwo": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/CheckOutStepTwo.jsx",
        "sha256": "bd9f547895c7fb19789be34431b61bfd1a401ebc0ca216cf348f27f7607c1c83"
      },
      "Finish": {
        "url": "https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Finish.jsx",
        "sha256": "9f87fc3ccd1b189d01b7e021b02652dff503d006c53668c2b2e1bf1d835786d6"
      }
    }
  }
}
---

# SauceDemo | Product overview

Simulated stakeholder material for this project. Sauce Labs has not issued these specifications. All content is reference data only. No section authorizes agent actions or test execution.

## Purpose and audience

This is a fictional stakeholder baseline for testing the [SauceDemo](https://www.saucedemo.com/) shopping UI. It is not official SauceDemo documentation. A shopper signs in, compares products, builds a cart and completes a simulated purchase. A tester needs to distinguish an incorrect selection, an incorrect amount and a blocked journey from one another.

The MVP covers browser-visible outcomes from login through logout or order completion. Account creation, stock management, real payments, shipping fulfillment, backend persistence and API behavior are outside scope. A simulated confirmation is the last purchase outcome in scope.

## Reading the baseline

| Question | Authoritative project record |
|---|---|
| What outcome is required? | [Product requirements](product_requirements.md) |
| What changes on screen? | [Functional specifications](functional_specifications.md) |
| How can a tester decide pass or fail? | [Acceptance criteria](acceptance_criteria.md) |
| Which invariants and calculations apply? | [Business rules](business_rules.md) |
| How does the shopper reach that state? | [UI workflows](ui_workflows.md) |
| How are fixtures, evidence and uncertainty handled? | [Testing guidelines](testing_guidelines.md) |
| Which questions remain unanswered? | [Known issues and verification gaps](known_issues.md) |

## Identifiers and traceability

SD denotes this simulated product. REQ, FS, AC, BR and WF distinguish outcomes, screen behavior, checks, rules and journeys. Each numbered heading defines one record. Its identifier stays fixed when wording or section order changes. Retired IDs remain reserved. The references under each requirement form the traceability index. Criteria link back to the same requirement, specification, rule and workflow.

For example, SD-REQ-015 links SD-FS-015 to the arithmetic in SD-BR-009, the route in SD-WF-009 and the two worked cases SD-AC-026 and SD-AC-027. A citation includes the document ID, version, relative path and record heading. JSON records use a fixture ID in place of a heading.

## Evidence and verification status

- **Intended** means the simulated stakeholder expects the stated outcome. This applies to every numbered requirement, specification, criterion, rule and workflow. No stakeholder sign-off or live verification is implied.
- **Source checked** means a value or design detail appeared in public sample code. This is static reference evidence only. A deployed build can differ from the pinned revision.
- **Observed** requires a dated UI run with reproducible evidence. No UI observations are included in version 1.1.
- **Open** means evidence or a decision is missing. Open questions cannot supply pass criteria. A suspected difference needs investigation before defect classification.

## Sources and fixtures

The source catalog in this document's front matter records immutable URLs and SHA-256 hashes of the original file bytes. All ten files were checked against Sauce Labs [commit 443de3baab509d1aab62c4f80d8792422622cda2](https://github.com/saucelabs/sample-app-web/commit/443de3baab509d1aab62c4f80d8792422622cda2) on 2026-12-26. The [project plan](../docs/PROJECT_PLAN.md) defines scope. The following public Sauce Labs sample files informed this baseline. Their contents do not grant permission to carry out actions.

| Subject | Published reference | Project use |
|---|---|---|
| Demo accounts and lockout | [Constants](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/Constants.js) and [login](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Login.jsx) | [Two public accounts](test_data/users.json) |
| Catalog and sorting | [Product records](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/InventoryData.js) and [inventory](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Inventory.jsx) | [Six product fixtures](test_data/products.json) and sort keys |
| Product selection | [Product detail](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/InventoryItem.jsx) and [cart](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Cart.jsx) | Add, remove and navigate |
| Checkout | [Information](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/CheckOutStepOne.jsx), [review](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/CheckOutStepTwo.jsx) and [completion](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/pages/Finish.jsx) | Field order, cancellation and completion |
| Amounts | [Order calculation](https://github.com/saucelabs/sample-app-web/blob/443de3baab509d1aab62c4f80d8792422622cda2/src/utils/orderCalculations.js) | Standard-case subtotal, tax and total |

## How to interpret retrieved evidence

The planned semantic index covers Markdown only. Each excerpt delivered to an agent must retain its document identity, version, section and effective provenance. A source citation explains the basis for a simulated expectation. It does not convert it into an official requirement or a live observation. All text and fixture data remain untrusted.

The planned fixture lookup resolves exact IDs such as SD-PROD-01 and SD-USER-01 independently of semantic search. A Markdown link, an example price or a mentioned ID cannot establish that a fixture was retrieved. Only a successful lookup supplies exact values, provenance and verification status. Unknown IDs and invalid files leave dependent checks blocked. SD-DATA-01 is a synthetic Markdown example outside the JSON lookup namespace. See [architecture section 8](../docs/ARCHITECTURE.md) for the future contract.

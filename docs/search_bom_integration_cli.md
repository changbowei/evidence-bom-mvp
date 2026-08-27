# Operator-guided BOM Integration CLI

## Purpose

`scripts.search_bom_integration_cli` integrates an operator-selected qualified
item Claim and optional qualified material Claim into one controlled candidate
BOM Item. Qualification and integration are separate stages.

Planning delegates Claim eligibility and grouping to the existing web BOM
integration dry-run gate. The final item is checked by the existing BOM and
material validators. An integration decision requires explicit confirmation;
application requires a second explicit confirmation.

## Support And Material Rules

`supporting_claims` contains qualified item Claim IDs only. It cannot contain
Evidence IDs, Evidence Candidate IDs, snippets, URLs, or search rank. Evidence
remains support for Claims rather than direct BOM support.

When a qualified material Claim explicitly states a material name, the
material field group records `material_known`, that reviewed value, the
material Claim, and its formal Evidence. Generic material support does not
justify a grade or composition, so both remain explicit unknown values.

Qualified process-related Claims are listed as excluded. They remain normal
Claims, BOM-integration-ineligible, and unintegrated. No manufacturing process
field is created.

## Commands

```bash
python -m scripts.search_bom_integration_cli status --root . --item-claim-id claim_web_search_housing_exists --material-claim-id claim_web_search_housing_material_abs
python -m scripts.search_bom_integration_cli plan-integration --root . --bom-item-id item_web_search_housing --item-claim-id claim_web_search_housing_exists --material-claim-id claim_web_search_housing_material_abs --decision-id web_bom_integration_decision_search_demo_001 --reviewer operator --rationale "Qualified item and material Claims support a controlled housing BOM Item."
python -m scripts.search_bom_integration_cli create-decision --root . --decision-file /path/to/completed_bom_integration_decision.json --confirm-decision
python -m scripts.search_bom_integration_cli apply-integration --root . --decision-id web_bom_integration_decision_search_demo_001 --confirm-integration
python -m scripts.search_bom_integration_cli verify-bom --root . --bom-item-id item_web_search_housing
```

Successful application refreshes generated views. Those views remain
non-authoritative and must not be edited as truth. No unrelated Conflict,
Unknown, Gap, search, or research workflow runs automatically.


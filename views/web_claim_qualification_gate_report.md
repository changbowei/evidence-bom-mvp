# Web Claim Qualification Gate Report

generated_view: true
source_of_truth: false
generated_from: stores/claim and stores/review
do_not_edit_as_truth: true

- status: passed
- passed: true
- web_claim_count: 3
- qualified_web_claim_count: 3
- bom_integration_eligible_count: 2
- process_boundary_restricted_count: 1
- qualification_decision_count: 1
- qualification_application_count: 1
- bom_integration_performed_count: 0
- bom_item_created_count: 1
- invalid_claim_count: 0
- next_recommended_step: Codex Step 39 - Web-derived BOM Integration Gate

## Blocking Issues
- None.

## Limitations
- Qualified web Claims are not automatically integrated into BOM Items.
- BOM integration remains deferred to Step 39.
- Process-related web Claims may qualify only as normal source-explicit Claims.

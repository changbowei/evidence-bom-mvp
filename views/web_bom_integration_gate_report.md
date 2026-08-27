# Web BOM Integration Gate Report

generated_view: true
source_of_truth: false
generated_from: stores/claim, stores/evidence, stores/source
do_not_edit_as_truth: true

- status: passed
- passed: true
- qualified_web_claim_count: 3
- bom_eligible_claim_count: 2
- process_boundary_restricted_count: 1
- dry_run_bom_item_plan_count: 1
- actual_web_bom_object_count: 1
- bom_integration_performed_count: 2
- claim_bom_integration_performed_count: 2
- direct_evidence_to_bom_violation_count: 0
- material_conflict_detected_count: 0
- next_recommended_step: Codex Step 39B - Controlled Web BOM Integration Fixture

## Dry-run Plans
- item_web_device_001_housing: housing; material=ABS; dry_run_only=true

## Blocking Issues
- None.

## Limitations
- Step 39A is dry-run only and does not create BOM Items.
- Qualified web Claims are evaluated for future integration only.
- Actual web-derived BOM integration is deferred to Step 39B.

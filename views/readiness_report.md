# Readiness Report

generated_view: true
source_of_truth: false
generated_from: readiness inputs
do_not_edit_as_truth: true

- status: ready_with_limitations
- passed: true
- fixture_id: test_device_002_material_known
- blocking_reason_count: 0
- limitation_count: 9

## Release Gates
- policy_gate: passed | blocks_release: false | Policy validator passed.
- validation_gate: passed | blocks_release: false | Validation runner passed.
- expected_checks_gate: passed | blocks_release: false | Expected checks passed.
- audit_replay_gate: passed | blocks_release: false | Audit Replay passed.
- view_consistency_gate: passed | blocks_release: false | Required generated views are present and marked read-only.
- traceability_gate: passed | blocks_release: false | Traceability checks passed.
- unknown_gap_explicitness_gate: warning | blocks_release: false | Unresolved Unknown or Gap objects are explicit.
- material_gate: warning | blocks_release: false | Material uncertainty is explicit.
- review_structure_gate: warning | blocks_release: false | No review decisions exist yet.
- process_boundary_gate: passed | blocks_release: false | Process boundary policy passed.

## Downstream Handoff Gates
- material_field_presence_gate: passed | blocks_handoff: false | Material fields are present when BOM Items exist.
- material_uncertainty_visibility_gate: passed | blocks_handoff: false | Material uncertainty remains visible when present.
- downstream_limitation_gate: warning | blocks_handoff: false | Downstream limitations are explicit.
- audit_reference_gate: passed | blocks_handoff: false | Audit Replay report is available.
- process_boundary_gate: passed | blocks_handoff: false | Process boundary policy passed.

## Blocking Reasons
- None.

## Limitations
- Unknown Values remain explicit.
- Gap Reports remain explicit.
- Material uncertainty remains explicit.
- Expected checks are partial fixture checks and do not require a complete gold BOM.
- Reports summarize passed runs without listing every check line.
- Replay reconstructs event order and object transitions from audit records.
- Replay reports are not readiness decisions.
- Replay does not modify knowledge objects.
- No complete gold BOM is present for this fixture.

# Multi-fixture E2E Report

generated_view: true
source_of_truth: false
generated_from: multi-fixture E2E suite
do_not_edit_as_truth: true

- status: passed
- passed: true
- fixture_count: 5
- blocking_issue_count: 0

## Fixtures
- test_device_001: passed | readiness: ready_with_limitations
- test_device_002_material_known: passed | readiness: ready_with_limitations
- test_device_003_process_boundary: passed | readiness: ready_with_limitations
- test_device_004_material_conflict: passed | readiness: ready_with_limitations
- test_device_005_bad_source_exclusion: passed | readiness: ready_with_limitations

## Suite Checks
- fixture_suite_runner: passed
- test_device_001_closure: passed
- audit_replay: passed
- policy_validator: passed
- validation_runner: passed
- boundary_status: passed

## Blocking Issues
- None.

## Limitations
- All fixture readiness statuses are expected to remain ready_with_limitations.
- Fixtures are controlled regression packets, not complete gold BOMs.
- The suite verifies existing deterministic E2E behavior and does not create final BOM truth.

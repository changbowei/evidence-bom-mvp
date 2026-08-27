# Fixture Suite Report

generated_view: true
source_of_truth: false
generated_from: fixture suite runner
do_not_edit_as_truth: true

- status: passed
- passed: true
- fixture_count: 5
- blocking_issue_count: 0

## Fixtures
- test_device_001: passed
- test_device_002_material_known: passed
- test_device_003_process_boundary: passed
- test_device_004_material_conflict: passed
- test_device_005_bad_source_exclusion: passed

## Gate Status
- test_device_001_closure: passed
- policy: passed
- validation: passed

## Blocking Issues
- None.

## Limitations
- Fixture suite validates fixture packet quality and regression intent only.
- Only test_device_001 is treated as the current full end-to-end fixture.
- Additional fixtures are not run through the pipeline yet.
- Suite execution does not create or repair knowledge objects.

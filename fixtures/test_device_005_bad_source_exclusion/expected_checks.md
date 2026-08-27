# Expected Checks

- wrong-target Source can be excluded before Evidence, Claim, or BOM Item creation.
- excluded Source cannot produce Evidence.
- require_file: stores/source/source_test_device_005_wrong_target.json
- require_status: stores/source/source_test_device_005_wrong_target.json | excluded
- require_text: stores/source/source_test_device_005_wrong_target.json | wrong-target
- require_file: views/source_view.md
- require_text: views/source_view.md | source_test_device_005_wrong_target
- require_policy_passed:
- require_validation_passed:

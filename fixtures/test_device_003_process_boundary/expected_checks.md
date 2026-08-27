# Expected Checks

- require_file: stores/source/source_test_device_003_manual.json
- require_file: stores/evidence/evidence_test_device_003_housing_process_wording.json
- require_file: stores/claim/claim_test_device_003_source_explicit_process_related.json
- require_file: stores/claim/claim_test_device_003_housing_material_abs.json
- require_file: stores/bom/item_test_device_003_housing.json
- require_file: views/downstream_handoff_view.md
- require_object_type: stores/claim/claim_test_device_003_source_explicit_process_related.json | Claim
- require_status: stores/claim/claim_test_device_003_source_explicit_process_related.json | qualified
- require_status: stores/claim/claim_test_device_003_housing_material_abs.json | qualified
- require_text: stores/claim/claim_test_device_003_source_explicit_process_related.json | source-explicit process-related
- require_text: stores/bom/item_test_device_003_housing.json | "material_status": "material_known"
- require_text: stores/bom/item_test_device_003_housing.json | "material_name": "ABS"
- require_text: stores/bom/item_test_device_003_housing.json | claim_test_device_003_housing_material_abs
- require_text: stores/bom/item_test_device_003_housing.json | evidence_test_device_003_housing_material_abs
- require_policy_passed:
- require_validation_passed:

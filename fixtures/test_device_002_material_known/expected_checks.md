# Expected Checks

- require_file: stores/source/source_test_device_002_manual.json
- require_file: stores/evidence/evidence_test_device_002_housing_material_abs.json
- require_file: stores/claim/claim_test_device_002_housing_material_abs.json
- require_file: stores/bom/item_test_device_002_housing.json
- require_file: views/evidence_bom_view.md
- require_file: views/material_view.md
- require_object_type: stores/bom/item_test_device_002_housing.json | BOM Item
- require_status: stores/claim/claim_test_device_002_housing_material_abs.json | qualified
- require_text: stores/bom/item_test_device_002_housing.json | "material_status": "material_known"
- require_text: stores/bom/item_test_device_002_housing.json | "material_name": "ABS"
- require_text: stores/bom/item_test_device_002_housing.json | claim_test_device_002_housing_material_abs
- require_text: stores/bom/item_test_device_002_housing.json | evidence_test_device_002_housing_material_abs
- require_policy_passed:
- require_validation_passed:

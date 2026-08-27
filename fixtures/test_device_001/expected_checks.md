# Expected Checks

- require_file: stores/source/source_test_device_001_manual.json
- require_file: stores/evidence/evidence_test_device_001_battery_pack.json
- require_file: stores/claim/claim_test_device_001_battery_pack_exists.json
- require_file: stores/bom/item_test_device_001_battery_pack.json
- require_file: stores/unknown_gap/unknown_test_device_001_battery_pack_material.json
- require_file: stores/unknown_gap/gap_test_device_001_battery_pack_material.json
- require_file: views/evidence_bom_view.md
- require_object_type: stores/bom/item_test_device_001_battery_pack.json | BOM Item
- require_status: stores/bom/item_test_device_001_battery_pack.json | candidate
- require_material_unknown: stores/bom/item_test_device_001_battery_pack.json
- require_unknown_reason: stores/unknown_gap/unknown_test_device_001_battery_pack_material.json | not found
- require_gap: stores/unknown_gap/gap_test_device_001_battery_pack_material.json
- require_policy_passed:
- require_validation_passed:

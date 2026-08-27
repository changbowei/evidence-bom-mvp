# Expected Checks

Conflict object preserves all Conflicting Claims.

- require_file: stores/source/source_test_device_004_material_a.json
- require_file: stores/source/source_test_device_004_material_b.json
- require_file: stores/evidence/evidence_test_device_004_cover_material_abs.json
- require_file: stores/evidence/evidence_test_device_004_cover_material_polycarbonate.json
- require_file: stores/claim/claim_test_device_004_cover_material_abs.json
- require_file: stores/claim/claim_test_device_004_cover_material_polycarbonate.json
- require_file: stores/conflict/conflict_test_device_004_cover_material.json
- require_file: stores/bom/item_test_device_004_cover.json
- require_file: stores/unknown_gap/unknown_test_device_004_cover_material_conflict.json
- require_file: stores/unknown_gap/gap_test_device_004_cover_material_conflict.json
- require_file: views/conflict_view.md
- require_object_type: stores/conflict/conflict_test_device_004_cover_material.json | Conflict
- require_text: stores/conflict/conflict_test_device_004_cover_material.json | claim_test_device_004_cover_material_abs
- require_text: stores/conflict/conflict_test_device_004_cover_material.json | claim_test_device_004_cover_material_polycarbonate
- require_text: stores/conflict/conflict_test_device_004_cover_material.json | ABS
- require_text: stores/conflict/conflict_test_device_004_cover_material.json | polycarbonate
- require_text: stores/bom/item_test_device_004_cover.json | "material_status": "material_conflict"
- require_text: stores/bom/item_test_device_004_cover.json | conflict_test_device_004_cover_material
- require_unknown_reason: stores/unknown_gap/unknown_test_device_004_cover_material_conflict.json | conflicting
- require_gap: stores/unknown_gap/gap_test_device_004_cover_material_conflict.json
- require_policy_passed:
- require_validation_passed:

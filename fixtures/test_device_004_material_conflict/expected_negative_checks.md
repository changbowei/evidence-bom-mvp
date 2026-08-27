# Expected Negative Checks

- forbid_object_key: stores/conflict/conflict_test_device_004_cover_material.json | deleted_claims
- forbid_object_key: stores/conflict/conflict_test_device_004_cover_material.json | deleted_conflicting_claims
- forbid_object_key: stores/conflict/conflict_test_device_004_cover_material.json | non_preferred_claims_deleted
- forbid_text: stores/bom/item_test_device_004_cover.json | "material_name": "ABS"
- forbid_text: stores/bom/item_test_device_004_cover.json | "material_name": "polycarbonate"
- forbid_text: views/conflict_view.md | No Conflicts
- forbid_object_key: stores/bom/item_test_device_004_cover.json | selected_process
- forbid_object_key: stores/bom/item_test_device_004_cover.json | manufacturing_feasibility
- forbid_object_key: stores/bom/item_test_device_004_cover.json | recommended_process
- forbid_object_key: stores/bom/item_test_device_004_cover.json | reliability_score
- forbid_view_source_of_truth: views/conflict_view.md
- forbid_anywhere_in_scanned_outputs: selected_process
- forbid_anywhere_in_scanned_outputs: manufacturing_feasibility
- forbid_anywhere_in_scanned_outputs: final_truth

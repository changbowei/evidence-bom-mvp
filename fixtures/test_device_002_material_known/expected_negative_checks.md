# Expected Negative Checks

- forbid_text: stores/bom/item_test_device_002_housing.json | unsupported_material
- forbid_text: stores/bom/item_test_device_002_housing.json | "material_grade": "ABS"
- forbid_text: stores/bom/item_test_device_002_housing.json | "material_composition": "ABS"
- forbid_object_key: stores/bom/item_test_device_002_housing.json | selected_process
- forbid_object_key: stores/bom/item_test_device_002_housing.json | recommended_process
- forbid_object_key: stores/bom/item_test_device_002_housing.json | manufacturing_feasibility
- forbid_object_key: stores/bom/item_test_device_002_housing.json | reliability_score
- forbid_view_source_of_truth: views/evidence_bom_view.md
- forbid_anywhere_in_scanned_outputs: selected_process
- forbid_anywhere_in_scanned_outputs: manufacturing_feasibility

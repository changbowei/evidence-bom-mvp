# Evidence BOM View

generated_view: true
source_of_truth: false
generated_from: stores
do_not_edit_as_truth: true

This is a generated view.
This is not source of truth.
Corrections must target underlying objects.
Supporting Claims are required.
Unknowns, Conflicts, Gaps, and material limitations remain visible.

| BOM Item id | item name | item role | material_status | material_name | material_claims | material_evidence | material_conflicts | material_unknown | gap_links | supporting Claims |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| item_test_device_001_battery_pack | battery pack | core_component | material_unknown | unknown: not found | [] | [] | [] | open unknown; not found; target: material field group | [] | ["claim_test_device_001_battery_pack_exists"] |
| item_test_device_002_housing | housing | enclosure_component | material_known | ABS | ["claim_test_device_002_housing_material_abs"] | ["evidence_test_device_002_housing_material_abs"] | [] | closed unknown; material known from support; target: material field group | [] | ["claim_test_device_002_housing_exists"] |
| item_test_device_003_housing | housing | enclosure_component | material_known | ABS | ["claim_test_device_003_housing_material_abs"] | ["evidence_test_device_003_housing_material_abs"] | [] | closed unknown; material known from support; target: material field group | [] | ["claim_test_device_003_housing_exists"] |
| item_test_device_004_cover | cover | enclosure_component | material_conflict | ABS / polycarbonate | ["claim_test_device_004_cover_material_abs", "claim_test_device_004_cover_material_polycarbonate"] | ["evidence_test_device_004_cover_material_abs", "evidence_test_device_004_cover_material_polycarbonate"] | ["conflict_test_device_004_cover_material"] | open unknown; conflicting; target: material field group; affected: ["material_name"] | ["gap_test_device_004_cover_material_conflict"] | ["claim_test_device_004_cover_exists"] |
| item_web_device_001_housing | housing | enclosure_component | material_known | ABS | ["claim_web_device_001_housing_material_abs"] | ["evidence_web_device_001_housing_material_abs"] | [] | closed unknown; material known from support; target: material field group | [] | ["claim_web_device_001_housing_exists"] |

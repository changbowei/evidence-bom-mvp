# Material View

generated_view: true
source_of_truth: false
generated_from: stores
do_not_edit_as_truth: true

Material uncertainty remains visible.

| BOM Item id | material category | material name | material grade | composition | coating / surface finish | material status | material confidence | material applicability | material claims | material evidence | material unknown | material conflicts | material gaps |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| item_test_device_001_battery_pack | unknown: not found | unknown: not found | unknown: not found | unknown: not found | unknown: not found |  |  |  |  |  | open unknown; not found; target: material field group |  |  |
| item_test_device_002_housing | unknown: not stated by material support | ABS | unknown: not stated by material support | unknown: not stated by material support | unknown: not stated by material support | material_known |  | unknown | ["claim_test_device_002_housing_material_abs"] | ["evidence_test_device_002_housing_material_abs"] | closed unknown; material known from support; target: material field group | [] | [] |
| item_test_device_003_housing | unknown: not stated by material support | ABS | unknown: not stated by material support | unknown: not stated by material support | unknown: not stated by material support | material_known |  | unknown | ["claim_test_device_003_housing_material_abs"] | ["evidence_test_device_003_housing_material_abs"] | closed unknown; material known from support; target: material field group | [] | [] |
| item_test_device_004_cover | unknown: conflicting | conflicting: ABS / polycarbonate | unknown: conflicting | unknown: conflicting | unknown: conflicting | material_conflict |  | unknown | ["claim_test_device_004_cover_material_abs", "claim_test_device_004_cover_material_polycarbonate"] | ["evidence_test_device_004_cover_material_abs", "evidence_test_device_004_cover_material_polycarbonate"] | open unknown; conflicting; target: material field group; affected: ["material_name"] | ["conflict_test_device_004_cover_material"] | ["gap_test_device_004_cover_material_conflict"] |
| item_web_device_001_housing | unknown: not stated by material support | ABS | unknown: not stated by material support | unknown: not stated by material support | unknown: not stated by material support | material_known |  | unknown | ["claim_web_device_001_housing_material_abs"] | ["evidence_web_device_001_housing_material_abs"] | closed unknown; material known from support; target: material field group | [] | [] |

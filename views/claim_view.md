# Claim View

generated_view: true
source_of_truth: false
generated_from: stores
do_not_edit_as_truth: true

Claim is not BOM Item.

| Claim id | Claim status | Claim type | target field or relation | Claim value | applicability | supporting Evidence | related BOM Items |
| --- | --- | --- | --- | --- | --- | --- | --- |
| claim_test_device_001_battery_pack_exists | qualified | item_existence | item_existence | battery pack | unknown | ["evidence_test_device_001_battery_pack"] | [] |
| claim_test_device_002_housing_exists | qualified | item_existence | item_existence | housing | unknown | ["evidence_test_device_002_housing_exists"] | [] |
| claim_test_device_002_housing_material_abs | qualified | material_name | material_name | ABS | unknown | ["evidence_test_device_002_housing_material_abs"] | [] |
| claim_test_device_003_housing_exists | qualified | item_existence | item_existence | housing | unknown | ["evidence_test_device_003_housing_exists"] | [] |
| claim_test_device_003_housing_material_abs | qualified | material_name | material_name | ABS | unknown | ["evidence_test_device_003_housing_material_abs"] | [] |
| claim_test_device_003_source_explicit_process_related | qualified | source-explicit process-related | source_explicit_process_related_information | Source states housing is injection molded | unknown | ["evidence_test_device_003_housing_process_wording"] | [] |
| claim_test_device_004_cover_exists | qualified | item_existence | item_existence | cover | unknown | ["evidence_test_device_004_cover_exists"] | [] |
| claim_test_device_004_cover_material_abs | qualified | material_name | material_name | ABS | unknown | ["evidence_test_device_004_cover_material_abs"] | [] |
| claim_test_device_004_cover_material_polycarbonate | qualified | material_name | material_name | polycarbonate | unknown | ["evidence_test_device_004_cover_material_polycarbonate"] | [] |
| claim_web_device_001_housing_exists | qualified | item_existence | item_existence | true | unknown | ["evidence_web_device_001_housing_exists"] | ["item_web_device_001_housing"] |
| claim_web_device_001_housing_material_abs | qualified | material | material_name | ABS | unknown | ["evidence_web_device_001_housing_material_abs"] | ["item_web_device_001_housing"] |
| claim_web_device_001_source_explicit_process_related | qualified | source-explicit process-related | source_explicit_process_related_information | source page states the housing is injection molded ABS | unknown | ["evidence_web_device_001_housing_process_wording"] | [] |

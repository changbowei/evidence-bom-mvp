# Source View

generated_view: true
source_of_truth: false
generated_from: stores
do_not_edit_as_truth: true

Source is not Evidence.
Source cannot directly create BOM Item.

| Source id | status | source type | file reference | target context | applicability | quality note |
| --- | --- | --- | --- | --- | --- | --- |
| source_test_device_001_manual | qualified | manual | sources/source_test_device_001_manual.txt | test device | unknown | Controlled fixture excerpt. |
| source_test_device_002_manual | qualified | manual | sources/source_test_device_002_manual.txt | test device | unknown | Controlled fixture excerpt for known material. |
| source_test_device_003_manual | qualified | manual | sources/source_test_device_003_manual.txt | test device | unknown | Controlled fixture excerpt with source-explicit process wording. |
| source_test_device_004_material_a | qualified | manual | sources/source_test_device_004_material_a.txt | test device | unknown | Controlled fixture Source A states cover material as ABS. |
| source_test_device_004_material_b | qualified | manual | sources/source_test_device_004_material_b.txt | test device | unknown | Controlled fixture Source B states cover material as polycarbonate. |
| source_test_device_005_wrong_target | excluded | manual | sources/source_test_device_005_wrong_target.txt | test device | wrong-target | Excluded wrong-target Source; not eligible for Evidence production. |
| source_web_device_001_manual | candidate | webpage | sources/source_web_device_001_manual.txt | Web Demo Device | unknown | Registered from Web Source Candidate; cache and qualification pending. |

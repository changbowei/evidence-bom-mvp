# Unknown / Gap View

generated_view: true
source_of_truth: false
generated_from: stores
do_not_edit_as_truth: true

Unknown Values and Gap Reports are shown separately.
Gap Report does not replace Unknown Value, and Unknown Value does not replace Gap Report.

## Unknown Values
| Unknown id | status | unknown target | affected field or relation | unknown reason | related objects |
| --- | --- | --- | --- | --- | --- |
| unknown_test_device_001_battery_pack_material | open unknown | item_test_device_001_battery_pack | material_name | not found | [{"object_id": "item_test_device_001_battery_pack", "object_type": "BOM Item"}] |
| unknown_test_device_004_cover_material_conflict | open unknown | item_test_device_004_cover | material_name | conflicting | [{"object_id": "item_test_device_004_cover", "object_type": "BOM Item"}, {"object_id": "conflict_test_device_004_cover_material", "object_type": "Conflict"}] |

## Gap Reports
| Gap id | status | gap target | gap type | missingness description | impact | related objects |
| --- | --- | --- | --- | --- | --- | --- |
| gap_test_device_001_battery_pack_material | open gap | item_test_device_001_battery_pack | missing_material | Battery pack material is not specified by the fixture Source. | Limits downstream use until material is resolved. | [{"object_id": "item_test_device_001_battery_pack", "object_type": "BOM Item"}, {"object_id": "unknown_test_device_001_battery_pack_material", "object_type": "Unknown Value"}] |
| gap_test_device_004_cover_material_conflict | open gap | item_test_device_004_cover | material_conflict | Cover material has conflicting Source-backed Claims. | Blocks downstream use until material conflict is reviewed or resolved. | [{"object_id": "item_test_device_004_cover", "object_type": "BOM Item"}, {"object_id": "conflict_test_device_004_cover_material", "object_type": "Conflict"}, {"object_id": "unknown_test_device_004_cover_material_conflict", "object_type": "Unknown Value"}] |

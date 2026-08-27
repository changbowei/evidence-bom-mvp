# test_device_004_material_conflict End-to-End Fixture

`test_device_004_material_conflict` exercises material Conflict preservation.
It is not a complete gold BOM.

The fixture has two qualified Sources with contradictory material statements:

- Source A supports a material Claim that the cover material is ABS.
- Source B supports a material Claim that the cover material is polycarbonate.

The runner preserves both Claims and creates a Conflict object. No preferred
material is selected by default, and neither Claim is deleted or hidden.

The BOM Item material state remains `material_conflict` with explicit material
Unknown and Gap objects for the unresolved conflict. The fixture does not infer
material grade, infer material composition, or resolve the conflict by guessing.

No manufacturing process selection is performed.

The expected final readiness is `ready_with_limitations`, not fake ready,
because the fixture is partial and material conflict remains explicit.

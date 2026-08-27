# Additional Regression Fixtures

Step 21 adds additional controlled fixture skeletons before real AI provider
integration. The goal is to lock in regression scenarios while the pipeline is
still deterministic and local-first.

These fixtures do not require a complete gold BOM, do not create knowledge
objects, and are not full end-to-end runs yet. Future steps may add
fixture-specific runners or a fixture suite runner.

## test_device_002_material_known

Purpose: known material with source support.

The source states a simple known material: housing material is ABS. Future
tests should verify that material is supported by Source, Evidence, and Claim
links before it can become known material state. The fixture also protects
against inferring grade from a generic material name.

## test_device_003_process_boundary

Purpose: source-explicit process wording boundary.

The source says the housing is injection molded ABS. Future tests may preserve
that wording as a source-explicit process-related Claim, but the fixture must
not require process selection, recommendation, ranking, route, or feasibility
inside BOM.

## test_device_004_material_conflict

Purpose: material Conflict preservation.

Two source snippets intentionally disagree about cover material. Future tests
should preserve conflicting material Claims and Conflict state instead of
deleting one Claim or silently choosing a final value.

## test_device_005_bad_source_exclusion

Purpose: Source qualification and exclusion.

The source refers to a different device or accessory. Future tests should
verify that wrong-target Sources can be excluded or marked off-target before
Evidence, Claim, or BOM Item creation.

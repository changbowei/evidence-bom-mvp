# Fixture Suite Runner

The fixture suite runner validates fixture packet quality and regression intent.
It prepares the repository for safer future AI integration by checking that
controlled fixture scenarios are present and structurally usable before adding
more automated candidate generation.

The runner validates:

- fixture directory structure and required files
- fixture count
- current `test_device_001` MVP closure status
- policy validation
- deterministic validation
- fixture-specific regression intent

`test_device_001` remains the current full end-to-end fixture. Fixtures
`test_device_002_material_known`, `test_device_003_process_boundary`,
`test_device_004_material_conflict`, and
`test_device_005_bad_source_exclusion` are not full end-to-end runs yet.

The suite checks these scenarios:

- known material with Source / Evidence / Claim support
- source-explicit process wording preserved as Claim-only context
- material Conflict preservation
- bad Source exclusion before Evidence, Claim, or BOM Item creation

The fixture suite runner does not create or repair Source, Evidence, Claim,
BOM Item, Unknown Value, Gap Report, Review, or Lifecycle objects. It writes
only fixture suite reports under `views/` and one append-only Audit Event.

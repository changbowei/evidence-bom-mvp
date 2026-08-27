# Release Notes: MVP v0.1

`mvp-v0.1` represents a local-first Evidence BOM foundation. It is not a
production BOM system and does not produce an official complete BOM.

Implemented foundation:

- local file-based object stores
- Source -> Evidence -> Claim -> BOM Item separation
- policy loader and forbidden-pattern validation
- object store conventions
- append-only Audit Event foundation
- deterministic validation runner
- Source registry and Source qualification
- text extraction artifact handling
- Evidence object creation
- Claim object creation and validation
- BOM Item integration from qualified / accepted Claims
- material field group handling
- explicit Unknown Value and Gap Report generation
- structured Human Review packet generation and application
- generated conceptual views
- expected checks runner
- Audit Replay
- readiness reporting
- MVP closure checks
- mock-only AI candidate packet preparation
- fixture registry and fixture suite runner
- deterministic E2E runners for five fixtures
- multi-fixture E2E suite closure
- MVP toolkit CLI wrapper

Regression fixtures:

- `test_device_001` covers explicit material Unknown and Gap.
- `test_device_002_material_known` covers known material with Claim and
  Evidence support.
- `test_device_003_process_boundary` covers source-explicit process wording as
  Claim-only context.
- `test_device_004_material_conflict` covers material Conflict preservation.
- `test_device_005_bad_source_exclusion` covers wrong-target Source exclusion.

Limitations:

- fixtures are partial regression packets
- readiness is expected to be `ready_with_limitations`
- no complete gold BOM exists
- generated views are not source of truth
- AI support is mock-only and candidate-only
- no production API, UI, or database exists
- no manufacturing process selection is implemented
- real AI provider integration is deferred

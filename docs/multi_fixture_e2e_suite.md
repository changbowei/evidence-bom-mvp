# Multi-fixture E2E Suite

Step 24 closes the current deterministic multi-fixture E2E regression suite.
It verifies the five controlled fixtures together:

- `test_device_001` covers explicit material Unknown and Gap.
- `test_device_002_material_known` covers known material with Claim and
  Evidence support.
- `test_device_003_process_boundary` covers source-explicit process wording as
  Claim-only context.
- `test_device_004_material_conflict` covers material Conflict preservation.
- `test_device_005_bad_source_exclusion` covers wrong-target Source exclusion.

All fixture readiness results are expected to be `ready_with_limitations`
because these fixtures are partial regression packets, not complete gold BOMs.
The suite must not report fake ready.

The suite does not create final BOM truth, does not enable real AI provider
integration, and does not add manufacturing process reasoning. It may invoke
existing idempotent fixture runners when fixture state is missing, but its own
closure work writes only the multi-fixture report and one append-only Audit
Event.

Future work can add more fixtures, improve CLI usability, or plan real AI
provider integration while preserving the existing Source -> Evidence -> Claim
-> BOM Item guardrails.

# Command Reference

## Tests

```bash
python -m unittest discover -s tests
```

## Policy And Validation

```bash
python -m scripts.policy_validator --root .
python -m scripts.validation_runner --root .
```

## Fixture Checks And Reports

```bash
python -m scripts.expected_checks_runner run-expected-checks --root . --fixture-id test_device_001
python -m scripts.audit_replay replay-audit --root .
python -m scripts.fixture_suite_runner run-fixture-suite --root .
python -m scripts.multi_fixture_e2e_suite --root .
python -m scripts.mvp_closure_check --root . --fixture-id test_device_001
```

## MVP Toolkit

```bash
python -m scripts.mvp_toolkit status --root .
python -m scripts.mvp_toolkit run-checks --root .
python -m scripts.mvp_toolkit list-fixtures --root .
python -m scripts.mvp_toolkit report-index --root .
```

## Check Profiles

```bash
python -m scripts.check_profiles fast --root .
python -m scripts.check_profiles web --root .
python -m scripts.check_profiles acceptance --root .
python -m scripts.check_profiles release --root .
python -m scripts.check_profiles runtime-summary --root .
python -m scripts.check_profiles profile-report --root .
python -m scripts.test_runtime_profiler profile --root .
```

Use `fast` for routine local edits, `web` for web-assisted candidate workflow
changes, `acceptance` after targeted step tests, `runtime-summary` for
inspection-only runtime visibility, and `release` for release-style closure.

## Web Claim Qualification Gate

```bash
python -m scripts.web_claim_qualification_gate build-decision --root . --decision-id web_claim_qualification_decision_web_device_001_000001 --claim-id claim_web_device_001_housing_exists --claim-id claim_web_device_001_housing_material_abs --claim-id claim_web_device_001_source_explicit_process_related --rationale "Converted web Claims are supported by reviewed converted Evidence and captured cached Source provenance."
python -m scripts.web_claim_qualification_gate apply-decision --root . --decision-id web_claim_qualification_decision_web_device_001_000001
python -m scripts.web_claim_qualification_gate list-decisions --root .
python -m scripts.web_claim_qualification_gate qualification-gate-check --root .
```

The gate may qualify reviewed converted web Claims, but it does not create or
integrate BOM Items.

## Web BOM Integration Gate Dry-run

```bash
python -m scripts.web_bom_integration_gate dry-run --root .
python -m scripts.web_bom_integration_gate gate-check --root .
python -m scripts.web_bom_integration_gate list-eligible-claims --root .
```

The dry-run gate evaluates future BOM integration eligibility only. It does not
create BOM Items or update BOM stores.

## Controlled Web BOM Integration Application

```bash
python -m scripts.web_bom_integration_applier build-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001 --rationale "Qualified web item and material Claims passed the dry-run gate and are approved for controlled BOM integration."
python -m scripts.web_bom_integration_applier apply-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001
python -m scripts.web_bom_integration_applier application-check --root .
```

The controlled application creates only `item_web_device_001_housing`, supported
by qualified web Claims. It does not use Evidence directly and does not map
process-related Claims into BOM fields.

## Manual Web E2E Closure

```bash
python -m scripts.web_manual_e2e_closure --root .
```

The closure check verifies the controlled manual web-assisted chain from Web
Source Candidate through reviewed conversion, Claim qualification, controlled
BOM integration, and generated Evidence BOM view. It writes closure reports
only and may append one Audit Event.

## Web Fetch Adapter Planning

```bash
python -m scripts.web_fetch_adapter_planning_check --root .
```

The planning check verifies that future web fetch adapter design remains
disabled by default, operator-controlled, provenance-preserving, cache-only,
and unable to create Evidence, Claims, or BOM Items during fetch.

## Mock Web Fetch Adapter

```bash
python -m scripts.web_fetch_adapter adapter-check --root .
python -m scripts.web_fetch_adapter mock-fetch --root . --source-id source_web_manual_001 --mock-input-file /path/to/saved_webpage.txt --artifact-id web_cache_artifact_source_web_manual_001_mock_000001
python -m scripts.web_fetch_adapter list-mock-results --root .
```

The Step 44 adapter supports mock/local-file fetch only. It does not fetch live
URLs and does not create Evidence, Claims, or BOM Items.

## Mock Search Result Adapter

```bash
python -m scripts.web_search_result_adapter validate-mock-results --root . --input-file fixtures/web_search_mock_001/search_results.json
python -m scripts.web_search_result_adapter create-source-candidates --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.web_search_result_adapter list-candidate-packets --root .
python -m scripts.web_search_result_adapter adapter-check --root .
```

The Step 45 adapter reads local mock search result JSON only. It may create Web
Source Candidate packets, but it does not perform live search, fetch URLs,
register Sources, or create Evidence, Claims, or BOM Items.

## Mocked Search Demo Closure

```bash
python -m scripts.web_search_demo_closure --root .
```

The Step 46 closure verifies the mocked search-result path through Web Source
Candidate packet creation only. It does not create Source, Evidence, Claim,
BOM, Conflict, Unknown, Gap, or Review objects.

## Mock Search Candidate Release Check

```bash
python -m scripts.web_search_mock_release_check --root .
```

The Step 47 release check verifies the mocked search fixture, adapter report,
demo closure report, candidate-only packet, disabled runtime state, downstream
object exclusion, and web-assisted v0.2 baseline stability.

## Live Search Adapter Planning Check

```bash
python -m scripts.live_search_adapter_planning_check --root .
```

The Step 48 planning check verifies that future live search remains disabled
by default, operator-controlled, provenance-preserving, and candidate-only. It
does not perform live search, call search engines, fetch URLs, require API
keys, or create Source, Evidence, Claim, BOM, Review, Conflict, Unknown, or Gap
objects.

## Disabled Live Search Adapter

```bash
python -m scripts.live_search_adapter adapter-check --root .
python -m scripts.live_search_adapter try-live-search --root . --search-query "web demo device housing material" --target-device-context "web demo device"
python -m scripts.live_search_adapter mock-search --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_via_live_adapter_001
```

The Step 49 live path is intentionally blocked and the blocked command exits
nonzero. Mock mode reads local JSON and may create only a candidate lifecycle
packet through the existing mock adapter.

## Search Workflow CLI Demo

```bash
python -m scripts.search_workflow_cli status --root .
python -m scripts.search_workflow_cli demo --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.search_workflow_cli demo --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_cli_001 --create-packet
python -m scripts.search_workflow_cli next-commands --root . --packet-id web_source_candidate_packet_mock_search_001
```

Step 50 is a local candidate-only walkthrough. Status and next-command guidance
do not mutate stores. Explicit create mode may write only a Web Source
Candidate lifecycle packet through the existing mock adapter.

## Operator-guided Source Registration

```bash
python -m scripts.search_source_registration_cli status --root . --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.search_source_registration_cli list-candidates --root . --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.search_source_registration_cli plan-registration --root . --packet-id web_source_candidate_packet_mock_search_001 --candidate-id web_source_candidate_packet_mock_search_001_candidate_001 --source-id source_web_search_registration_demo_001
python -m scripts.search_source_registration_cli register-source --root . --packet-id web_source_candidate_packet_mock_search_001 --candidate-id web_source_candidate_packet_mock_search_001_candidate_001 --source-id source_web_search_registration_demo_001 --confirm-registration
python -m scripts.search_source_registration_cli verify-source --root . --source-id source_web_search_registration_demo_001
```

The first three commands are read-only for knowledge stores. Registration
requires exact candidate selection and confirmation; it never selects by rank.
It creates pending Source metadata only and does not fetch, cache, qualify,
extract, or create downstream objects.

## Operator-guided Mock Cache Capture

```bash
python -m scripts.search_source_cache_cli status --root . --source-id source_web_search_registration_demo_001
python -m scripts.search_source_cache_cli plan-cache --root . --source-id source_web_search_registration_demo_001 --input-file fixtures/web_device_001_candidate_conversion/saved_webpage.txt --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001
python -m scripts.search_source_cache_cli cache-source --root . --source-id source_web_search_registration_demo_001 --input-file fixtures/web_device_001_candidate_conversion/saved_webpage.txt --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001 --confirm-cache
python -m scripts.search_source_cache_cli verify-cache --root . --source-id source_web_search_registration_demo_001 --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001
python -m scripts.search_source_cache_cli next-commands --root . --source-id source_web_search_registration_demo_001
```

Status, planning, and next-command guidance are read-only. Confirmed cache
capture reads only the supplied local file and delegates to existing
cache/provenance behavior. It does not fetch a URL, qualify the Source, or
create Evidence candidates or downstream knowledge objects.

## Operator-guided Source Qualification

```bash
python -m scripts.search_source_qualification_cli status --root . --source-id source_web_search_registration_demo_001
python -m scripts.search_source_qualification_cli plan-qualification --root . --source-id source_web_search_registration_demo_001 --decision-id source_qualification_search_demo_001 --rationale "Cached content matches the target device and provenance is captured."
python -m scripts.search_source_qualification_cli qualify-source --root . --source-id source_web_search_registration_demo_001 --decision-id source_qualification_search_demo_001 --rationale "Cached content matches the target device and provenance is captured." --confirm-qualification
python -m scripts.search_source_qualification_cli verify-source --root . --source-id source_web_search_registration_demo_001
```

Planning is read-only. Qualification or exclusion requires a rationale and an
explicit confirmation. Qualification changes only Source qualification
metadata and never starts extraction.

## Operator-guided Evidence Candidates

```bash
python -m scripts.search_evidence_candidate_cli status --root . --source-id source_web_search_registration_demo_001
python -m scripts.search_evidence_candidate_cli plan-extraction --root . --source-id source_web_search_registration_demo_001 --packet-id web_evidence_candidate_packet_search_demo_001 --target-term housing --target-term material
python -m scripts.search_evidence_candidate_cli extract-candidates --root . --source-id source_web_search_registration_demo_001 --packet-id web_evidence_candidate_packet_search_demo_001 --target-term housing --target-term material --confirm-extraction
python -m scripts.search_evidence_candidate_cli verify-packet --root . --packet-id web_evidence_candidate_packet_search_demo_001
```

Confirmed extraction writes only a candidate lifecycle packet containing
verbatim, location-preserving excerpts. It does not create formal Evidence or
run Claim, review, or BOM stages.

## Operator-guided Claim Candidates

```bash
python -m scripts.search_claim_candidate_cli status --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001
python -m scripts.search_claim_candidate_cli plan-generation --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --packet-id web_claim_candidate_packet_search_demo_001
python -m scripts.search_claim_candidate_cli generate-candidates --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --packet-id web_claim_candidate_packet_search_demo_001 --confirm-generation
python -m scripts.search_claim_candidate_cli verify-packet --root . --packet-id web_claim_candidate_packet_search_demo_001
```

Confirmed generation writes only a Claim Candidate lifecycle packet using
Evidence Candidate references. It does not create formal Claims or a Review
Packet.

## Operator-guided Structured Review Packet

```bash
python -m scripts.search_candidate_review_cli status --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001
python -m scripts.search_candidate_review_cli plan-review --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001 --review-packet-id web_candidate_review_packet_search_demo_001
python -m scripts.search_candidate_review_cli create-review-packet --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001 --review-packet-id web_candidate_review_packet_search_demo_001 --confirm-review-packet
python -m scripts.search_candidate_review_cli verify-review-packet --root . --review-packet-id web_candidate_review_packet_search_demo_001
```

The resulting packet remains pending review. It is not a Review Decision and
does not authorize conversion or BOM integration.

## Operator-guided Review Decision

```bash
python -m scripts.search_review_decision_cli status --root . --review-packet-id web_candidate_review_packet_search_demo_001
python -m scripts.search_review_decision_cli plan-decision --root . --review-packet-id web_candidate_review_packet_search_demo_001 --decision-id web_candidate_review_decision_search_demo_001 --reviewer operator --rationale "Candidate excerpts and proposed Claims match the cached qualified Source."
python -m scripts.search_review_decision_cli build-template --root . --review-packet-id web_candidate_review_packet_search_demo_001 --decision-id web_candidate_review_decision_search_demo_001 --reviewer operator --rationale "Candidate excerpts and proposed Claims match the cached qualified Source."
python -m scripts.search_review_decision_cli record-decision --root . --decision-file /path/to/completed_review_decision.json --confirm-decision
```

Planning and template generation are read-only. A confirmed decision records
candidate outcomes but does not apply conversion or authorize BOM integration.

## Operator-guided Candidate Conversion

```bash
python -m scripts.search_candidate_conversion_cli status --root . --decision-id web_candidate_review_decision_search_demo_001
python -m scripts.search_candidate_conversion_cli plan-conversion --root . --decision-id web_candidate_review_decision_search_demo_001
python -m scripts.search_candidate_conversion_cli apply-conversion --root . --decision-id web_candidate_review_decision_search_demo_001 --confirm-conversion
python -m scripts.search_candidate_conversion_cli verify-application --root . --application-id web_candidate_review_application_web_candidate_review_decision_search_demo_001
```

Confirmed conversion creates candidate Evidence and unqualified candidate
Claims only. Rejected or deferred candidates create no formal objects, and no
BOM command runs automatically.

## Operator-guided Claim Qualification

```bash
python -m scripts.search_claim_qualification_cli status --root . --claim-id claim_web_search_housing_exists --claim-id claim_web_search_housing_material_abs
python -m scripts.search_claim_qualification_cli plan-qualification --root . --decision-id web_claim_qualification_decision_search_demo_001 --claim-id claim_web_search_housing_exists --claim-id claim_web_search_housing_material_abs --reviewer operator --rationale "Reviewed converted Claims have complete Evidence and Source provenance."
python -m scripts.search_claim_qualification_cli create-decision --root . --decision-file /path/to/completed_claim_qualification_decision.json --confirm-qualification
python -m scripts.search_claim_qualification_cli apply-qualification --root . --decision-id web_claim_qualification_decision_search_demo_001 --confirm-application
```

Decision recording and application are separately confirmed. Qualification
requires converted Evidence and qualified cached Source traceability and does
not integrate a BOM Item.

## Operator-guided BOM Integration

```bash
python -m scripts.search_bom_integration_cli status --root . --item-claim-id claim_web_search_housing_exists --material-claim-id claim_web_search_housing_material_abs
python -m scripts.search_bom_integration_cli plan-integration --root . --bom-item-id item_web_search_housing --item-claim-id claim_web_search_housing_exists --material-claim-id claim_web_search_housing_material_abs --decision-id web_bom_integration_decision_search_demo_001 --reviewer operator --rationale "Qualified item and material Claims support a controlled housing BOM Item."
python -m scripts.search_bom_integration_cli create-decision --root . --decision-file /path/to/completed_bom_integration_decision.json --confirm-decision
python -m scripts.search_bom_integration_cli apply-integration --root . --decision-id web_bom_integration_decision_search_demo_001 --confirm-integration
```

Only qualified Claims support the candidate BOM Item. Material comes from a
qualified material Claim, process Claims remain excluded, and decision and
application require separate confirmations.

## Isolated Operator Search-to-BOM Closure

```bash
python -m scripts.run_operator_search_to_bom_demo --root .
```

This command exercises every separately confirmed mock-search workflow stage
inside a temporary workspace. It performs no live search or fetch and writes
no demo knowledge objects back to the repository root. Only the closure report
and one append-only report audit event persist.

## Operator Workflow Release Check

```bash
python -m scripts.operator_workflow_release_check --root .
```

The release gate reruns the isolated workflow, prior release checks, runtime
profiles, policy validation, deterministic validation, and Audit Replay in
disposable workspaces. A clean result recommends
`ready_to_tag_operator_web_research_v0.3`; live search and fetch remain disabled.

## Live Search Provider Readiness

```bash
python -m scripts.live_search_provider_contract_demo --root .
python -m scripts.live_search_provider_adapter adapter-check --root .
python -m scripts.live_search_provider_adapter plan-search --root . --search-query "web demo device housing material" --target-device-context "web demo device"
python -m scripts.live_search_readiness_check --root .
```

These commands validate the offline fake-provider contract, disabled provider
execution boundary, candidate URL policy, credential redaction, and readiness
for a future opt-in provider. They perform no network operation and create no
Source, Evidence, Claim, or BOM object.

## Web v0.2 Release Check

```bash
python -m scripts.web_v0_2_release_check --root .
```

The v0.2 release check verifies the controlled manual web-assisted baseline,
including v0.1 checks, manual web E2E closure, controlled web BOM integration,
generated views, and runtime boundaries. It recommends
`ready_to_tag_web_assisted_v0.2` only when the controlled path is traceable and
bounded.

## Fixture Runners

```bash
python -m scripts.run_test_device_001 --root .
python -m scripts.run_test_device_002_material_known --root .
python -m scripts.run_test_device_003_process_boundary --root .
python -m scripts.run_test_device_004_material_conflict --root .
python -m scripts.run_test_device_005_bad_source_exclusion --root .
```

These commands are local-first and use Python standard library modules only.

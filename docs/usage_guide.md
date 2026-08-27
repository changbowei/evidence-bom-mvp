# Usage Guide

This MVP is intended for local deterministic regression work. It exercises the
object-store flow without claiming a complete official BOM.

## Recommended Local Workflow

1. Run the fast profile.
2. Run policy and validation checks.
3. Run the targeted unit test for the module being changed.
4. Run web or acceptance profiles when the step touches the web-assisted path.
5. Run full discovery once before release tagging or broad shared-module merges.
6. Inspect generated reports under `views/`.

```bash
python -m scripts.check_profiles fast --root .
python -m scripts.policy_validator --root .
python -m scripts.validation_runner --root .
python -m unittest tests/test_<target>.py -v
```

For routine edits, use the fast check profile before running the slower release
path:

```bash
python -m scripts.check_profiles fast --root .
```

For web-assisted candidate workflow changes, use:

```bash
python -m scripts.check_profiles web --root .
```

For step acceptance after targeted tests, use the acceptance profile:

```bash
python -m scripts.check_profiles acceptance --root .
```

For runtime visibility without expensive checks, use:

```bash
python -m scripts.check_profiles runtime-summary --root .
python -m scripts.test_runtime_profiler profile --root .
```

For release-style closure, use the release profile and then run full discovery
once:

```bash
python -m scripts.check_profiles release --root .
python -m unittest discover -s tests
```

The fast profile is a developer workflow shortcut, not a weaker acceptance
standard. Do not run full discovery repeatedly during ordinary development.
Release checks remain authoritative.

## Web Claim Qualification

After the controlled web conversion fixture creates reviewed converted web
Claims, Step 38 can qualify those Claims through a separate gate:

```bash
python -m scripts.web_claim_qualification_gate build-decision --root . --decision-id web_claim_qualification_decision_web_device_001_000001 --claim-id claim_web_device_001_housing_exists --claim-id claim_web_device_001_housing_material_abs --claim-id claim_web_device_001_source_explicit_process_related --rationale "Converted web Claims are supported by reviewed converted Evidence and captured cached Source provenance."
python -m scripts.web_claim_qualification_gate apply-decision --root . --decision-id web_claim_qualification_decision_web_device_001_000001
python -m scripts.web_claim_qualification_gate qualification-gate-check --root .
```

Qualified web Claims still do not create BOM Items. Web-derived BOM integration
remains deferred to a later gate.

## Web BOM Integration Dry-run

Step 39A can evaluate whether qualified web Claims would be eligible for future
BOM integration:

```bash
python -m scripts.web_bom_integration_gate dry-run --root .
python -m scripts.web_bom_integration_gate gate-check --root .
```

This is report-only. It does not create BOM Items, update `stores/bom/`, or mark
Claim integration as performed.

## Controlled Web BOM Integration

Step 39B applies an explicit reviewed integration decision for the controlled
web fixture:

```bash
python -m scripts.web_bom_integration_applier build-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001 --rationale "Qualified web item and material Claims passed the dry-run gate and are approved for controlled BOM integration."
python -m scripts.web_bom_integration_applier apply-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001
python -m scripts.web_bom_integration_applier application-check --root .
```

The resulting BOM Item is still generated from object-store state. It is not an
official complete BOM. The process-related web Claim remains excluded from BOM
process fields.

## Manual Web E2E Closure

Step 40 verifies the completed controlled manual web-assisted chain without
rebuilding it:

```bash
python -m scripts.web_manual_e2e_closure --root .
```

## Disabled-by-default Fetch Planning

Step 43 documents how a future web fetch adapter must remain disabled by
default and cache-only:

```bash
python -m scripts.web_fetch_adapter_planning_check --root .
```

This check does not fetch URLs. It verifies planning language for explicit
operator control, provenance metadata, prompt injection handling, no live
internet tests, and no Evidence/Claim/BOM creation during fetch.

## Mock Web Fetch Adapter

Step 44 adds a disabled-by-default mock adapter skeleton:

```bash
python -m scripts.web_fetch_adapter adapter-check --root .
python -m scripts.web_fetch_adapter mock-fetch --root . --source-id source_web_manual_001 --mock-input-file /path/to/saved_webpage.txt --artifact-id web_cache_artifact_source_web_manual_001_mock_000001
```

Mock fetch reads a local file only. It creates cache/provenance artifacts
through the existing cache workflow and does not create Evidence, Claims, BOM
Items, or extracted artifacts.

## Mock Search Result Adapter

Step 45 adds local/mock search result intake:

```bash
python -m scripts.web_search_result_adapter validate-mock-results --root . --input-file fixtures/web_search_mock_001/search_results.json
python -m scripts.web_search_result_adapter create-source-candidates --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.web_search_result_adapter adapter-check --root .
```

Search results, snippets, and URLs are not Evidence. The adapter writes only
candidate lifecycle packets for later Source registration and cache/provenance
steps.

Step 46 closes the mocked search demo path without crossing into downstream
knowledge objects:

```bash
python -m scripts.web_search_demo_closure --root .
```

The closure report confirms that the mock payload remains local-only, snippets
and URLs are not Evidence, and the only object output is a Web Source Candidate
packet. Source registration, cache/provenance, qualification, Evidence
Candidate extraction, Claim Candidate generation, review, conversion, Claim
qualification, and BOM integration remain separate later stages.

Step 47 performs release-style closure for the mocked search candidate baseline:

```bash
python -m scripts.web_search_mock_release_check --root .
```

The release check recommends `ready_to_tag_web_search_mock_v0.2.1` only when
the mock search fixture, adapter report, demo closure, candidate packet,
disabled runtime state, downstream object exclusion, and web-assisted v0.2
baseline checks all pass.

Step 48 plans a future live search adapter without implementing live search:

```bash
python -m scripts.live_search_adapter_planning_check --root .
```

The planning check confirms live search is disabled by default, no background
search or release-check live search is allowed, search results/snippets/URLs
remain non-Evidence, rank is not authority, and any future output remains
candidate-only. It does not require API keys and does not create Source,
Evidence, Claim, BOM, Review, Conflict, Unknown, or Gap objects.

Step 49 adds the disabled boundary skeleton:

```bash
python -m scripts.live_search_adapter adapter-check --root .
python -m scripts.live_search_adapter try-live-search --root . --search-query "web demo device housing material" --target-device-context "web demo device"
```

The second command must return `status: blocked` and exit nonzero. This is the
expected safety behavior, not a runtime failure. Local mock JSON can be passed
to the `mock-search` subcommand when a candidate-only lifecycle packet is
needed; it never creates Source, Evidence, Claim, or BOM objects.

Step 50 provides a local operator walkthrough:

```bash
python -m scripts.search_workflow_cli status --root .
python -m scripts.search_workflow_cli demo --root . --input-file fixtures/web_search_mock_001/search_results.json --packet-id web_source_candidate_packet_mock_search_001
python -m scripts.search_workflow_cli next-commands --root . --packet-id web_source_candidate_packet_mock_search_001
```

The walkthrough validates the local fixture and candidate-only packet, reports
disabled live/network/fetch state, and prints manual next commands without
executing them. Add `--create-packet` only when a new candidate lifecycle
packet is intentionally required. Search snippets and URLs remain non-Evidence.

## Web v0.2 Release Check

Step 41 verifies the controlled manual web-assisted v0.2 baseline:

```bash
python -m scripts.web_v0_2_release_check --root .
```

The release check runs v0.1 baseline checks, verifies the manual web E2E
closure, checks the controlled web BOM Item, confirms generated view rendering,
and scans for runtime boundary violations. A
`ready_to_tag_web_assisted_v0.2` recommendation means the controlled local
baseline is ready to tag. It does not enable real web search, live URL fetch,
or real AI provider extraction.

## Fixture Runners

Each deterministic fixture runner exercises a controlled scenario:

```bash
python -m scripts.run_test_device_001 --root .
python -m scripts.run_test_device_002_material_known --root .
python -m scripts.run_test_device_003_process_boundary --root .
python -m scripts.run_test_device_004_material_conflict --root .
python -m scripts.run_test_device_005_bad_source_exclusion --root .
```

The multi-fixture suite verifies all current fixture states together:

```bash
python -m scripts.multi_fixture_e2e_suite --root .
```

## Core Reports

Run policy, validation, expected checks, Audit Replay, fixture suite, and MVP
closure directly when debugging a failure:

```bash
python -m scripts.policy_validator --root .
python -m scripts.validation_runner --root .
python -m scripts.expected_checks_runner run-expected-checks --root . --fixture-id test_device_001
python -m scripts.audit_replay replay-audit --root .
python -m scripts.fixture_suite_runner run-fixture-suite --root .
python -m scripts.mvp_closure_check --root . --fixture-id test_device_001
```

## Interpreting Readiness

`ready_with_limitations` is the expected status for current fixtures. It means
the guardrails passed and uncertainty is explicit, not that the BOM is complete.

Typical limitations include partial fixtures, no complete gold BOM, explicit
Unknown Values, Gap Reports, unresolved material conflict, or intentionally
excluded Sources.

Generated views may look tabular, but they are not source of truth.

## Register One Search Candidate Explicitly

Use `search_source_registration_cli` after reviewing a candidate-only packet.
Run `status`, `list-candidates`, and `plan-registration` first; these commands
do not mutate Source state. Supply an exact candidate ID and Source ID because
rank is not authority and the CLI does not make an automatic selection.

Only `register-source --confirm-registration` performs registration. It leaves
the new web Source uncached, pending qualification, unextracted, and not
Evidence eligible. Mock cache capture and Source qualification remain separate
operator commands. The URL and snippet remain discovery metadata, not Evidence.

## Capture A Local Mock Cache Explicitly

After explicit Source registration, use `search_source_cache_cli` to inspect
and plan cache capture. Status, planning, and next-command output do not mutate
the Source or cache. The operator must supply a local input file and explicit
artifact ID.

Only `cache-source --confirm-cache` performs capture. It writes paired cache
content and provenance metadata through the existing mock fetch adapter. No URL
is fetched. The cached Source remains pending qualification, unextracted, and
not Evidence eligible. Inspect the SHA-256 metadata before running a separate
Source qualification command; Evidence Candidate extraction remains deferred.

## Qualify A Cached Source Explicitly

Use `search_source_qualification_cli` after inspecting the Source and its cache
metadata. Build a read-only plan with a decision ID and rationale. Apply it only
with `--confirm-qualification`, or explicitly exclude the Source with a
separate exclusion decision and `--confirm-exclusion`.

Qualification does not extract content. Cached content remains Source content,
not Evidence, and the Source extraction state remains `not_extracted`.

## Extract Evidence Candidates Explicitly

For a qualified Source, use `search_evidence_candidate_cli` to plan local
target-term matching. The plan validates the cache path and hash but creates no
packet. `extract-candidates --confirm-extraction` creates one candidate-only
lifecycle packet with verbatim excerpts and line locations.

Evidence Candidates are not Evidence. Review and conversion are still
required, and no Claim Candidate, Claim, or BOM command is executed
automatically. Use the generated report and `verify-packet` output to inspect
the packet before proceeding manually.

## Generate Claim Candidates Explicitly

Use `search_claim_candidate_cli` after validating an Evidence Candidate
packet. Planning selects explicit candidate IDs or all packet candidates but
does not write state. Confirmed generation maps them deterministically into a
Claim Candidate lifecycle packet.

Claim Candidates use `evidence_candidate_refs`, not formal Evidence support.
Material values remain source-explicit, and process wording remains a
boundary-restricted candidate with a risk flag. No Review Packet or formal
knowledge object is created automatically.

## Create A Pending Structured Review Packet

Use `search_candidate_review_cli` as a separate stage after Claim Candidate
generation. Its plan validates the Evidence/Claim candidate relationship and
pairings. Confirmed creation writes only a pending Review Packet.

The Review Packet is not a decision: conversion remains blocked and BOM
integration remains forbidden. Inspect preserved excerpts, Source Locations,
pairings, and risk flags before creating any later structured decision.

## Record A Structured Review Decision

Use `search_review_decision_cli` to inspect the pending Review Packet and build
a read-only decision template. Complete an outcome and rationale for every
candidate. Accepted Claims must depend on accepted Evidence Candidates and
must name explicit target object IDs.

Record the completed file only with `--confirm-decision`. This writes the
Review Decision but does not convert candidates. Reviewer identity, overall
rationale, candidate outcomes, and process-boundary restrictions remain
auditable.

## Apply Reviewed Candidate Conversion

Use `search_candidate_conversion_cli` only after inspecting a recorded Review
Decision. Planning confirms target IDs are unused and accepted Claim
dependencies resolve to accepted Evidence Candidates. Apply only with
`--confirm-conversion`.

Converted Evidence preserves the verbatim excerpt, Source Location, cache
hash, and Review Decision. Converted Claims reference those formal Evidence
IDs and remain candidate and unqualified. Rejected and deferred candidates
create no objects. Claim qualification and BOM integration are not run.

## Qualify Reviewed Claims Explicitly

Use `search_claim_qualification_cli` after reviewed conversion. Its plan checks
formal Evidence support and complete registered Source, cache, provenance, and
qualification traceability. Record the decision explicitly, then apply it with
a separate confirmation.

Item and material Claims may become future BOM eligible. Process-related
source wording remains a normal qualified Claim with its boundary restriction
and is never BOM-integration-eligible. No BOM Item is created by qualification.

## Integrate Qualified Claims Explicitly

Use `search_bom_integration_cli` to plan one candidate BOM Item from a
qualified item Claim and optional qualified material Claim. Confirm the
integration decision first, inspect it, then separately confirm application.

The BOM Item links to Claims, not Evidence or candidate IDs. A material name is
copied only from the explicit qualified material Claim; unsupported grade and
composition remain unknown. Process-related Claims are recorded as excluded.
Generated views refresh after success but remain non-authoritative.

## Verify The Complete Operator Workflow In Isolation

Run `python -m scripts.run_operator_search_to_bom_demo --root .` to exercise
the local mock-search path from candidate intake through controlled BOM
integration. The runner first verifies that every unconfirmed mutation is
blocked, then performs each confirmed stage independently in a temporary root.

No live search, live fetch, or network access occurs. Temporary Source,
Evidence, Claim, Review, cache, Lifecycle, BOM, and audit objects are discarded
after traceability and generated-view checks. The repository receives only the
closure report and its single append-only report event.

## Check Operator Workflow Release Readiness

Run `python -m scripts.operator_workflow_release_check --root .` after the Step
57 closure report is current. The gate verifies every confirmation boundary,
root-store cleanliness, Source-to-BOM traceability, Claim-only BOM support,
known-material provenance, process exclusion, disabled adapters, prior release
baselines, runtime profiles, policy validation, deterministic validation, and
Audit Replay.

The recommendation applies only to the deterministic mock-search workflow.
It does not enable or certify live search, live fetch, provider clients,
background research, or one-shot search-to-BOM behavior.

## Validate Provider Preintegration Readiness

Run the offline provider contract demo before the readiness gate. The fake
provider normalizes local result data, flags unsafe URLs and duplicates, and
stops at a Search Result Candidate payload. It does not create a Web Source
Candidate packet or any knowledge object.

`python -m scripts.live_search_readiness_check --root .` verifies the
**CONDITIONAL_GO** risk review, disabled runtime and provider adapter,
credential redaction, URL policy, failure atomicity, untrusted-content policy,
candidate-only output, and accepted release baselines. A passing recommendation
means one future provider can be implemented behind explicit configuration and
operator confirmation; it does not turn on search or network access.

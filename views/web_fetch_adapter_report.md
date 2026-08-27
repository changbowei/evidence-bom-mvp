# Web Fetch Adapter Report

generated_view: true
source_of_truth: false
generated_from: disabled-by-default mock fetch adapter checks
do_not_edit_as_truth: true

- status: passed
- passed: true
- adapter_enabled: false
- live_fetch_enabled: false
- mock_fetch_enabled: true
- network_access_allowed: false
- mock_fetch_result_count: 0
- cache_artifact_count: 1
- evidence_created_count: 0
- claim_created_count: 0
- bom_created_count: 0
- blocking_issue_count: 0
- next_recommended_step: Codex Step 45 - Disabled-by-default Live Web Fetch Adapter Design Review or Search Result Adapter Planning

## Boundary Checks
- adapter_disabled_by_default: passed
- no_evidence_created_by_adapter: passed
- no_claim_created_by_adapter: passed
- no_bom_created_by_adapter: passed

## Runtime Checks
- no_live_fetch_runtime_markers: passed

## Blocking Issues
- None.

## Limitations
- Step 44 supports mock/local-file transport only.
- The adapter remains disabled for live network fetch.
- Mock fetch creates cache/provenance artifacts only and does not create Evidence, Claims, or BOM Items.

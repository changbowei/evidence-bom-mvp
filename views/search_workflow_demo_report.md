# Search Workflow Demo Report

generated_view: true
source_of_truth: false
generated_from: local candidate-only search workflow demo
do_not_edit_as_truth: true

- status: passed
- passed: true
- mode: demo
- fixture_path: fixtures/web_search_mock_001/search_results.json
- packet_id: web_source_candidate_packet_mock_search_001
- packet_exists: true
- packet_created: false
- candidate_count: 2
- live_search_enabled: false
- network_access_allowed: false
- live_fetch_enabled: false
- candidate_only_boundary_passed: true
- source_object_created_count: 0
- evidence_created_count: 0
- claim_created_count: 0
- bom_created_count: 0

## Informational Next Commands
- validate_web_source_candidates: `python -m scripts.web_source_candidate_intake validate-candidates --root .` (executed: false)
- list_candidate_packets: `python -m scripts.web_search_result_adapter list-candidate-packets --root .` (executed: false)
- register_source_explicitly: `python -m scripts.web_source_registry_adapter register-source --root . --packet-id web_source_candidate_packet_mock_search_001 --candidate-id <candidate_id> --source-id <source_id>` (executed: false)
- capture_local_cache_explicitly: `python -m scripts.web_fetch_adapter mock-fetch --root . --source-id <source_id> --mock-input-file <local_saved_page> --artifact-id <artifact_id>` (executed: false)
- qualify_source_separately: `python -m scripts.web_source_qualification qualify-source --root . --source-id <source_id> --rationale <reviewed_rationale>` (executed: false)
- preserve_candidate_boundary: `Informational: never treat search snippets or URLs as Evidence.` (executed: false)

## Blocking Issues
- None.

## Limitations
- The workflow accepts local mock search result JSON only.
- Live search, network access, and live URL fetch remain disabled.
- Search results, snippets, and URLs are not Evidence.
- Source registration and every downstream stage require separate explicit commands.

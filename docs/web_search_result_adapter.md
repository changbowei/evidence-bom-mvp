# Web Search Result Adapter

Step 45 introduces a disabled-by-default mocked search result adapter. It reads
local JSON payloads only. It does not perform live search, call search engines,
fetch URLs, call external APIs, require API keys, or use AI providers.

## Mock Search Payload

The adapter accepts a local payload with:

- `object_type: Mock Search Result Payload`
- `search_query`
- `target_device_context`
- `search_provider: mock_local_file`
- `live_search: false`
- `network_access: false`
- `results`

Each result may include title, URL, snippet, rank, and source type hint.

## Boundary

Search results are not Evidence. Snippets are not Evidence. URLs are not
Evidence. Search results are not Sources.

The adapter may convert valid mock results into a Web Source Candidate packet
under `stores/lifecycle/`. It does not create Source, Evidence, Claim, BOM,
Conflict, Unknown, Gap, or Review objects.

## Downstream Flow

Source registration is deferred to the existing Web Source Registry Adapter.
Cache/provenance capture is deferred to the existing cache and fetch paths.
Qualification, Evidence Candidate extraction, Claim Candidate generation,
review, conversion, Claim qualification, and BOM integration remain separate
gated workflows.

## Commands

Validate local mock results:

```bash
python -m scripts.web_search_result_adapter validate-mock-results \
  --root . \
  --input-file fixtures/web_search_mock_001/search_results.json
```

Create Web Source Candidate packets:

```bash
python -m scripts.web_search_result_adapter create-source-candidates \
  --root . \
  --input-file fixtures/web_search_mock_001/search_results.json \
  --packet-id web_source_candidate_packet_mock_search_001
```

List packets created by the adapter:

```bash
python -m scripts.web_search_result_adapter list-candidate-packets --root .
```

Run the adapter check:

```bash
python -m scripts.web_search_result_adapter adapter-check --root .
```

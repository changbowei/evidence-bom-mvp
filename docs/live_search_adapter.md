# Disabled Live Search Adapter

Codex Step 49 adds a boundary adapter, not a live search implementation. The
adapter lets callers construct and test a live-search-shaped request without
creating an accidental network path.

## Disabled State

Live search is disabled by default. Network access, provider clients, and live
mode are all disabled. No API keys are required, and no environment variable
can silently enable the adapter.

The `try-live-search` command is blocked by design. It returns a structured
result with `status: blocked`, zero candidate results, and zero Source,
Evidence, Claim, and BOM object creation counts. It exits nonzero so scripts do
not interpret the blocked attempt as a successful search.

## Mock Delegation

The `mock-search` command accepts a local JSON file only. It delegates to the
existing mock search result adapter and may create a candidate-only Web Source
Candidate packet under `stores/lifecycle/` when explicitly requested.

Search results remain candidates only. Search snippets and URLs are not
Evidence. Mock delegation does not register Sources, create Evidence or
Claims, or create BOM Items. All downstream workflows remain separate.

## Commands

```bash
python -m scripts.live_search_adapter adapter-check --root .
python -m scripts.live_search_adapter try-live-search --root . \
  --search-query "web demo device housing material" \
  --target-device-context "web demo device"
python -m scripts.live_search_adapter mock-search --root . \
  --input-file fixtures/web_search_mock_001/search_results.json \
  --packet-id web_source_candidate_packet_mock_search_via_live_adapter_001
```

Future live enablement requires a separate gated step. Step 49 contains no
provider call, search engine call, URL fetch, browser automation, or credential
path.

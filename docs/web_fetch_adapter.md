# Web Fetch Adapter

Step 44 introduces a disabled-by-default adapter skeleton. It does not perform
real internet access. The only supported transport is mock/local-file fetch,
where an operator supplies a local file and the adapter passes that file into
the existing web cache/provenance capture path.

## Default State

The adapter defaults to live fetch disabled:

- `adapter_enabled: false`
- `live_fetch_enabled: false`
- `network_access_allowed: false`
- `mock_fetch_enabled: true`
- `allowed_modes: ["mock_file"]`
- `default_mode: disabled`

No environment variable or API key can silently enable live fetch in this
step. Step 44 does not provide a live-fetch command or a network-enable flag.

## Mock Fetch

Mock fetch reads a local file and creates cache/provenance artifacts through
the existing cache module:

- `sources/web_cache/<artifact_id>.txt`
- `sources/web_cache/<artifact_id>.json`

The registered web Source cache metadata may be updated by the existing
provenance workflow. The cached content remains Source content only.

## Evidence Boundary

Mock fetch does not create Evidence, Claims, BOM Items, Conflicts, Unknown
Values, Gap Reports, extracted artifacts, or review decisions. A fetched or
cached page is not Evidence. A URL is not Evidence. A snippet is not Evidence.

Future Evidence Candidate extraction still requires the cached Source to pass
Source qualification and later deterministic extraction/review steps.

## Commands

Run the adapter boundary check:

```bash
python -m scripts.web_fetch_adapter adapter-check --root .
```

Run mock fetch for an eligible registered web Source and local file:

```bash
python -m scripts.web_fetch_adapter mock-fetch \
  --root . \
  --source-id source_web_manual_001 \
  --mock-input-file /path/to/saved_webpage.txt \
  --artifact-id web_cache_artifact_source_web_manual_001_mock_000001
```

List cache artifacts that match the mock-file result convention:

```bash
python -m scripts.web_fetch_adapter list-mock-results --root .
```

## Deferred Work

Any future live fetch adapter must be separately designed, explicitly gated,
operator-controlled, disabled by default, provenance-preserving, cache-only,
and incapable of directly creating Evidence, Claims, or BOM Items.

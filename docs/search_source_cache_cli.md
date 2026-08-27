# Operator-guided Mock Fetch and Cache CLI

Codex Step 52 adds an explicit operator boundary around local-file cache and
provenance capture. A registered web Source is not Evidence, and cached content
remains Source content.

## Inspect Cache Status

```bash
python -m scripts.search_source_cache_cli status --root . \
  --source-id source_web_search_registration_demo_001
```

Status is read-only. It reports the Source cache, provenance, qualification,
extraction, and Evidence eligibility states together with disabled live-fetch,
network, and live-search state.

## Plan Local Capture

```bash
python -m scripts.search_source_cache_cli plan-cache --root . \
  --source-id source_web_search_registration_demo_001 \
  --input-file fixtures/web_device_001_candidate_conversion/saved_webpage.txt \
  --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001
```

The input file is supplied by the operator and read locally. Planning validates
the pending registered Source, local file, explicit artifact ID, and disabled
runtime state. It does not update the Source, create cache artifacts, or append
a cache-capture Audit Event.

## Confirm Cache Capture

```bash
python -m scripts.search_source_cache_cli cache-source --root . \
  --source-id source_web_search_registration_demo_001 \
  --input-file fixtures/web_device_001_candidate_conversion/saved_webpage.txt \
  --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001 \
  --confirm-cache
```

Without `--confirm-cache`, the operation is blocked. With confirmation, the CLI
delegates to the existing mock fetch and cache-provenance modules. No URL is
opened and no network access occurs.

The operation creates:

- `sources/web_cache/<artifact_id>.txt`
- `sources/web_cache/<artifact_id>.json`

The metadata records the Source URL, manual import method, content path,
SHA-256 hash, captured provenance, and non-Evidence/non-extracted states. The
Source records the artifact but remains qualification `pending`,
`not_extracted`, and not Evidence eligible.

## Verify And Continue

```bash
python -m scripts.search_source_cache_cli verify-cache --root . \
  --source-id source_web_search_registration_demo_001 \
  --artifact-id web_cache_artifact_source_web_search_registration_demo_001_000001

python -m scripts.search_source_cache_cli next-commands --root . \
  --source-id source_web_search_registration_demo_001
```

Next commands are informational and are never executed automatically. An
operator must inspect cache metadata and its hash, validate provenance, and
qualify the Source separately before Evidence Candidate extraction can occur.

The generated JSON and Markdown reports under `views/` are summaries, not
source of truth.

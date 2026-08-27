# Web Cache Provenance

Step 30 captures saved web content from a local file supplied by the operator.
It does not fetch URLs, search the web, call external APIs, open browsers, or
inspect live pages.

A cached webpage is still Source content, not Evidence. Cache capture records
the content bytes, hash, local path, Source linkage, and provenance metadata so
later steps can decide whether the Source may be qualified and extracted.

## Manual Cache Import

The cache command reads a local file and writes:

- `sources/web_cache/<artifact_id>.txt`
- `sources/web_cache/<artifact_id>.json`

The text file stores the supplied local content. The JSON metadata records:

- registered web Source id
- URL and title metadata
- candidate packet and candidate id
- manual file import method
- input file path
- cached content path
- SHA-256 hash
- capture time
- cache and provenance status
- Evidence status as `not_evidence`
- extraction status as `not_extracted`

## Source Cache Status

After cache capture, the registered web Source may be updated with:

- `cache_status: cached`
- `provenance_status: captured`
- `cache_artifacts`
- `latest_cache_artifact`
- `cached_at`
- `extraction_status: not_extracted`
- `evidence_eligible: false`

The Source is not qualified by cache capture. A later qualification workflow
may mark the cached Source eligible for future Evidence candidate extraction.
Cache capture does not create Evidence, extracted artifacts, Claims, BOM Items,
Conflicts, Unknown Values, Gap Reports, Reviews, or generated BOM truth.

## Commands

Capture a local file as cached web Source content:

```bash
python -m scripts.web_cache_provenance cache-source \
  --root . \
  --source-id source_web_manual_001 \
  --input-file /path/to/saved_webpage.txt \
  --artifact-id web_cache_artifact_source_web_manual_001_000001
```

List cache artifacts:

```bash
python -m scripts.web_cache_provenance list-cache-artifacts --root .
```

Validate cache artifacts:

```bash
python -m scripts.web_cache_provenance validate-cache --root .
```

Write a cache provenance report:

```bash
python -m scripts.web_cache_provenance cache-check --root .
```

The report is written to:

- `views/web_cache_provenance_report.json`
- `views/web_cache_provenance_report.md`

## Deferred Work

Web Source qualification is implemented in Step 31. Web text extraction,
Evidence candidate generation, Claim candidate generation, review, and
conversion through existing object modules remain deferred to later steps.

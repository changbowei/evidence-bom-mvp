# Web Source Registry Adapter

Step 29 adds a local adapter that registers a validated Web Source Candidate as
a Source metadata object.

A registered Web Source is still not Evidence. It records a URL, title, snippet,
search query, target context, and candidate linkage so a later step can capture
cache/provenance and qualify the Source. The adapter does not fetch webpages,
open browsers, inspect page bodies, or create Evidence, Claims, BOM Items,
Conflicts, Unknowns, Gaps, or Review objects.

## Candidate To Source

The adapter reads a candidate packet from `stores/lifecycle/`, selects one
candidate, validates that it is still candidate-only, and writes a Source object
under `stores/source/`.

Registered web Sources use:

- `object_type: Source`
- `status: candidate`
- `source_origin: web_source_candidate`
- `cache_status: not_cached`
- `extraction_status: not_extracted`
- `qualification_status: pending`
- `evidence_eligible: false`

The Source also links back to:

- candidate packet id
- candidate id
- source URL
- discovery snippet
- search query

## Metadata Stub

The adapter writes a small metadata stub under `sources/` so the Source remains
compatible with existing file-reference conventions. The stub states that web
content has not been fetched and that URL/snippet metadata is not Evidence.

The stub is not webpage body content.

## Evidence Boundary

A registered web Source cannot produce Evidence in Step 29. Cache capture,
provenance, and later qualification are required before extraction or Evidence
candidate generation can be considered.

## Commands

Register a web Source from a candidate packet:

```bash
python -m scripts.web_source_registry_adapter register-source \
  --root . \
  --packet-id web_source_candidate_packet_manual_001 \
  --candidate-id web_source_candidate_packet_manual_001_candidate_001 \
  --source-id source_web_manual_001
```

List registered web Sources:

```bash
python -m scripts.web_source_registry_adapter list-web-sources --root .
```

Validate registered web Sources:

```bash
python -m scripts.web_source_registry_adapter validate-web-sources --root .
```

Write an adapter report:

```bash
python -m scripts.web_source_registry_adapter adapter-check --root .
```

The adapter report is written to:

- `views/web_source_registry_adapter_report.json`
- `views/web_source_registry_adapter_report.md`

## Related Cache Step

Step 30 may capture operator-supplied local cached content and provenance for a
registered web Source. Even after cache capture, the Source remains unqualified
and not evidence eligible until a later qualification workflow.

Step 31 may qualify or exclude a cached web Source for future Evidence
candidate extraction. Qualification still does not create Evidence, Claims, or
BOM Items.

## Deferred Work

Web text extraction, Evidence candidates, Claim candidates, and candidate
conversion remain deferred to later v0.2 steps.

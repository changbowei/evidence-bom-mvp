# Operator-guided Source Qualification CLI

## Purpose

`scripts.search_source_qualification_cli` separates an operator's Source
qualification decision from cache capture and Evidence Candidate extraction.
It operates only on a registered webpage Source whose local cache and
provenance have already been captured.

Cached Source content is not Evidence. Qualification records that a Source is
eligible for a later candidate-extraction stage; it does not extract content,
create an Evidence Candidate packet, or create formal Evidence, Claims, or BOM
Items.

## Explicit Decision

A qualification or exclusion plan requires an explicit Source ID, decision
ID, and non-empty rationale. Planning is read-only. The application commands
remain blocked until the matching confirmation flag is supplied:

```bash
python -m scripts.search_source_qualification_cli status --root . --source-id source_web_search_registration_demo_001
python -m scripts.search_source_qualification_cli plan-qualification --root . --source-id source_web_search_registration_demo_001 --decision-id source_qualification_search_demo_001 --rationale "Cached content matches the target device and provenance is captured."
python -m scripts.search_source_qualification_cli qualify-source --root . --source-id source_web_search_registration_demo_001 --decision-id source_qualification_search_demo_001 --rationale "Cached content matches the target device and provenance is captured." --confirm-qualification
python -m scripts.search_source_qualification_cli exclude-source --root . --source-id source_web_search_registration_demo_001 --decision-id source_exclusion_search_demo_001 --rationale "Cached content is off-target." --confirm-exclusion
```

Qualification requires a valid local cache artifact, matching SHA-256-backed
provenance, and an unextracted Source. A qualified Source becomes eligible for
Evidence Candidate extraction according to the existing Source qualification
convention. An excluded Source is not candidate eligible.

## Stage Boundary

Qualification and extraction require separate operator confirmations. The
qualification command never runs extraction and never invokes later Claim,
review, conversion, or BOM stages. Its generated report under `views/` is not
source of truth. Use `verify-source` to inspect the applied state and
`next-commands` for informational, non-executed guidance.


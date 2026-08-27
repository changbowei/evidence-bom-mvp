# Web v0.2 Release Check

Codex Step 41 verifies release readiness for the controlled manual
web-assisted v0.2 baseline.

This is not real web search. It does not fetch live URLs, call external APIs,
or enable real AI provider extraction. The release check inspects the local
controlled fixture state and generated reports that already exist in the
repository.

## What It Verifies

The check verifies:

- the v0.1 MVP release baseline still passes
- policy validation, deterministic validation, Audit Replay, MVP toolkit
  checks, and check profiles still pass
- the manual web E2E closure report exists and passed
- the controlled web traceability chain is intact
- `item_web_device_001_housing` exists as the controlled web-derived BOM Item
- the BOM Item is supported by qualified Claims, not Evidence directly
- `material_known` and `ABS` are present from material Claim support
- material grade and composition remain unknown unless separately supported
- process-related source wording remains excluded from BOM process fields
- generated views remain generated summaries and are not source of truth
- no live web runtime, live fetch, or real AI provider path is enabled

## Release Meaning

`ready_to_tag_web_assisted_v0.2` means the controlled manual web-assisted path
is ready for a local release tag. It does not mean the system performs real web
research. It does not mean generated views are official BOM truth.

v0.2 remains a controlled manual baseline: a saved local web page can pass
through candidate intake, Source registration, cache/provenance capture, Source
qualification, Evidence Candidate extraction, Claim Candidate generation,
structured review, reviewed conversion, Claim qualification, and controlled BOM
integration.

Real fetch/search/AI provider remain deferred.

## Command

```bash
python -m scripts.web_v0_2_release_check --root .
```

The command writes:

- `views/web_v0_2_release_report.json`
- `views/web_v0_2_release_report.md`

It may append one Audit Event. It does not create or repair Source, Evidence,
Claim, BOM, Conflict, Unknown / Gap, Review, Lifecycle, extracted, or source
content objects.

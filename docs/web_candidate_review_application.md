# Web Candidate Review Application

Codex Step 35 applies explicit structured review decisions to Web Evidence Candidates and Web Claim Candidates.

Review application is the first web-assisted step that may create real Evidence and Claim objects, but only after a stored Review Decision authorizes conversion. It does not create BOM Items, integrate BOM Items, resolve Conflicts, close Unknown Values, or fill Gap Reports.

## Decision Model

Review Decisions are stored under `stores/review/` as `Review Decision` objects.

Each decision records:

- the Review Packet being decided
- reviewer and rationale
- Evidence Candidate decisions
- Claim Candidate decisions
- target object ids for accepted candidates
- conversion flags
- boundary checks

Accepted candidates use `accept_for_conversion`. Rejected, deferred, or more-context decisions remain recorded but do not create Evidence or Claim objects.

## Evidence Conversion

An accepted Evidence Candidate may become an `Evidence` object under `stores/evidence/`.

Converted Evidence preserves:

- original web Source id
- cached source location
- cached content hash
- verbatim excerpt
- candidate id used for conversion
- Review Decision id

The converted Evidence remains candidate-status Evidence. It is traceable, but it is not a BOM row and does not directly create Claims or BOM Items.

## Claim Conversion

An accepted Claim Candidate may become a `Claim` object under `stores/claim/`.

Converted Claims must reference converted Evidence objects, not Evidence Candidate ids. They remain candidate status and are not qualified for BOM integration by this step.

Claim qualification and BOM integration are deferred to later deterministic workflow steps.

## Process Boundary

Source-explicit process-related wording may be converted only as a normal Claim when explicitly accepted by review.

The converted Claim keeps the source-explicit claim type, process-boundary risk flag, and safe target field. It must not create process selection, process recommendation, process entity, or manufacturing feasibility outputs.

## Validation

Run:

```bash
python -m scripts.web_candidate_review_applier application-check --root .
```

The report is written to:

- `views/web_candidate_review_application_report.json`
- `views/web_candidate_review_application_report.md`

Expected counts for Step 35:

- `bom_integration_performed_count` is `0`
- `claim_qualification_performed_count` is `0`

This confirms review application is conversion-only and still preserves Source → Evidence → Claim → BOM Item separation.

# Web Source Qualification

Step 31 qualifies or excludes registered cached Web Sources for future Evidence
candidate extraction.

A qualified cached Web Source is still not Evidence. Cached content remains
Source content until a later extraction step creates candidate artifacts and
the existing validation/review flow converts anything into Evidence or Claims.

## Qualification Requirements

A Web Source may be qualified only when it is:

- a `Source`
- a webpage Source registered from a Web Source Candidate
- linked to a Source URL and candidate packet
- cached with captured provenance
- linked to at least one cache artifact
- not extracted
- not marked as truth authority
- free of downstream shortcut fields

Qualification requires a non-empty rationale. The rationale records why the
cached Source is suitable for future Evidence candidate extraction.

## Qualification State

Qualifying a Source updates Source metadata:

- `qualification_status: qualified_for_evidence_candidate_extraction`
- `qualification_decision: qualified`
- `qualification_rationale`
- `qualified_at`
- `qualified_by`
- `evidence_candidate_eligible: true`
- `evidence_eligible: true`
- `qualification_history`

This eligibility is only for future candidate extraction. It does not create
Evidence and does not create extracted artifacts.

Step 32 uses this eligibility only to create Candidate Lifecycle packets with
verbatim cached-source excerpts. Those packets are Evidence Candidates, not
Evidence.

## Exclusion State

Excluding a Source updates Source metadata:

- `qualification_status: excluded`
- `qualification_decision: excluded`
- `qualification_rationale`
- `excluded_at`
- `excluded_by`
- `evidence_candidate_eligible: false`
- `evidence_eligible: false`
- `qualification_history`

Excluded web Sources cannot produce Evidence candidates.

## Commands

Qualify a cached web Source:

```bash
python -m scripts.web_source_qualification qualify-source \
  --root . \
  --source-id source_web_manual_001 \
  --decision-id web_source_qualification_decision_001 \
  --rationale "Cached page matches target device and has captured provenance."
```

Exclude a cached web Source:

```bash
python -m scripts.web_source_qualification exclude-source \
  --root . \
  --source-id source_web_manual_001 \
  --decision-id web_source_qualification_decision_002 \
  --rationale "Cached page is off-target or not reliable."
```

List qualification states:

```bash
python -m scripts.web_source_qualification list-qualification-states --root .
```

Write a qualification report:

```bash
python -m scripts.web_source_qualification qualification-check --root .
```

The report is written to:

- `views/web_source_qualification_report.json`
- `views/web_source_qualification_report.md`

## Deferred Work

Claim candidate generation, structured review, and conversion through existing
object modules remain deferred to later steps.

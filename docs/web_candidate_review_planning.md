# Web Candidate Review Planning

Codex Step 34 gathers Web Evidence Candidates and Web Claim Candidates into
structured Review Packets for later conversion decisions.

A Review Packet is not conversion. It does not create Evidence objects, Claim
objects, BOM Items, Conflicts, Unknown Values, Gap Reports, or extracted
artifacts. It preserves candidate excerpts, source locations, proposed Claim
statements, and risk flags so a reviewer can make a structured decision later.

## What The Planner Writes

The planner writes JSON Review Packets under `stores/review/` with
`object_type: Review Packet` and
`review_type: web_candidate_conversion_review`.

Each packet records:

- referenced Evidence Candidate packet ids
- referenced Claim Candidate packet ids
- candidate pairings
- proposed review actions
- conversion plan
- boundary checks
- reviewer decision required

The packet keeps `conversion_allowed: false` and
`bom_integration_allowed: false`.

## Conversion Is Deferred

The conversion plan explicitly states:

- no conversion is performed
- no BOM integration is performed
- Evidence object creation is deferred
- Claim object creation is deferred
- structured review decision is required

Future conversion must use existing deterministic Evidence and Claim creation
modules after review. Candidate ids are not treated as real Evidence or Claim
ids.

## Process Boundary

If a Claim Candidate preserves source-explicit process wording, the Review
Packet carries a `process_boundary` risk flag and proposes process boundary
review. The conversion plan states that any future conversion remains a normal
Claim only. It does not select, recommend, rank, or assess a manufacturing
process.

## Validation

Run:

```bash
python -m scripts.web_candidate_review_planner review-planning-check --root .
```

The report is written to:

- `views/web_candidate_review_report.json`
- `views/web_candidate_review_report.md`

Validation rejects packets that allow conversion, allow BOM integration, claim
Evidence or Claim creation, claim truth authority, use real Evidence support
fields inside Claim Candidates, or cross process-boundary guardrails.

## Deferred Work

Step 35 applies explicit structured decisions for web candidates. Step 34 only
creates review and conversion planning records.

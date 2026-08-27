# Operator-guided Candidate Conversion CLI

## Purpose

`scripts.search_candidate_conversion_cli` applies an already recorded and
accepted web candidate Review Decision. Planning is read-only. Application
requires `--confirm-conversion` and delegates conversion to the existing web
candidate review applier.

Decision recording and conversion are deliberately separate operator actions.
A decision can therefore be inspected and audited before any formal object is
created.

## Conversion Boundary

Accepted Evidence Candidates become formal Evidence objects with candidate
status. Their verbatim content, Source Location, cache hash, candidate origin,
and Review Decision ID are preserved.

Accepted Claim Candidates become normal Claim objects with candidate status.
Their `supporting_evidence` contains converted formal Evidence IDs, never
Evidence Candidate IDs. Converted Claims remain unqualified and cannot support
BOM integration until a later explicit qualification and integration gate.

Rejected and deferred candidates create no formal objects. Source-explicit
process-related candidates may convert only to normal Claims with their
process-boundary metadata and safe non-BOM target field preserved.

The Review Application records that Claim qualification, BOM integration,
Conflict resolution, and Unknown closure were not performed.

## Commands

```bash
python -m scripts.search_candidate_conversion_cli status --root . --decision-id web_candidate_review_decision_search_demo_001
python -m scripts.search_candidate_conversion_cli plan-conversion --root . --decision-id web_candidate_review_decision_search_demo_001
python -m scripts.search_candidate_conversion_cli apply-conversion --root . --decision-id web_candidate_review_decision_search_demo_001 --confirm-conversion
python -m scripts.search_candidate_conversion_cli verify-application --root . --application-id web_candidate_review_application_web_candidate_review_decision_search_demo_001
python -m scripts.search_candidate_conversion_cli next-commands --root . --application-id web_candidate_review_application_web_candidate_review_decision_search_demo_001
```

No next command is executed automatically. Claim qualification and BOM
integration remain separate future operator-confirmed stages.


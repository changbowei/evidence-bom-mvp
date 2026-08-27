# Operator-guided Review Decision CLI

## Purpose

`scripts.search_review_decision_cli` records a structured decision for a
pending web candidate Review Packet. A Review Packet only presents candidates;
it is not a decision and does not authorize conversion.

The operator must provide a decision ID, reviewer, and non-empty rationale.
Planning and template generation are read-only. Recording requires a completed
decision file and `--confirm-decision`.

## Candidate Decisions

Every Evidence Candidate and Claim Candidate receives one explicit outcome:

- `accept_for_conversion`
- `reject`
- `defer`
- `request_more_context`

An accepted Evidence Candidate requires a target formal Evidence ID. An
accepted Claim Candidate requires a target formal Claim ID and references to
accepted Evidence Candidates. Rejecting or deferring a candidate does not
create a formal object.

The decision keeps BOM integration unauthorized. Source-explicit
process-related wording may be accepted only as a normal boundary-restricted
Claim about the source wording. It cannot authorize a BOM process field.

## Commands

```bash
python -m scripts.search_review_decision_cli status --root . --review-packet-id web_candidate_review_packet_search_demo_001
python -m scripts.search_review_decision_cli plan-decision --root . --review-packet-id web_candidate_review_packet_search_demo_001 --decision-id web_candidate_review_decision_search_demo_001 --reviewer operator --rationale "Candidate excerpts and proposed Claims match the cached qualified Source."
python -m scripts.search_review_decision_cli build-template --root . --review-packet-id web_candidate_review_packet_search_demo_001 --decision-id web_candidate_review_decision_search_demo_001 --reviewer operator --rationale "Candidate excerpts and proposed Claims match the cached qualified Source."
python -m scripts.search_review_decision_cli record-decision --root . --decision-file /path/to/completed_review_decision.json --confirm-decision
python -m scripts.search_review_decision_cli verify-decision --root . --decision-id web_candidate_review_decision_search_demo_001
```

Review and edit the generated template outside the knowledge stores before
recording it. Decision recording creates no Evidence, Claim, Review
Application, or BOM Item. Conversion is a separate confirmed command.


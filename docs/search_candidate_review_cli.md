# Operator-guided Structured Review Packet CLI

## Purpose

`scripts.search_candidate_review_cli` gathers one validated Web Evidence
Candidate packet and its matching Claim Candidate packet into a pending,
structured Review Packet. Review planning is a separate explicitly confirmed
stage.

A Review Packet is not a Review Decision. It does not accept candidates,
authorize conversion, or authorize BOM integration.

## Commands

```bash
python -m scripts.search_candidate_review_cli status --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001
python -m scripts.search_candidate_review_cli plan-review --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001 --review-packet-id web_candidate_review_packet_search_demo_001
python -m scripts.search_candidate_review_cli create-review-packet --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --claim-packet-id web_claim_candidate_packet_search_demo_001 --review-packet-id web_candidate_review_packet_search_demo_001 --confirm-review-packet
python -m scripts.search_candidate_review_cli verify-review-packet --root . --review-packet-id web_candidate_review_packet_search_demo_001
```

Planning verifies packet relationships and resolves every
`evidence_candidate_refs` entry without writing review state. Creation remains
blocked without `--confirm-review-packet`.

## Pending Review Boundary

The confirmed output has `status: pending_review`, requires a reviewer
decision, and keeps conversion blocked. Its candidate pairings preserve the
verbatim excerpt and Source Location. The conversion plan explicitly records
that no conversion or BOM integration occurred and that formal Evidence and
Claim creation remain deferred.

When source-explicit process wording is present, the packet carries the
`process_boundary` risk flag, proposes explicit boundary review, and states
that any future conversion remains a normal Claim only. No Review Decision,
Review Application, Evidence, Claim, BOM, Conflict, Unknown, or Gap is created
automatically.


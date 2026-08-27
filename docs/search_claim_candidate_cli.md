# Operator-guided Claim Candidate CLI

## Purpose

`scripts.search_claim_candidate_cli` maps validated Web Evidence Candidates to
candidate-only Claim Candidates after explicit operator confirmation. The
mapping is deterministic and delegates to the existing web Claim Candidate
generator.

Evidence Candidate is not Evidence. Claim Candidate is not Claim. Because no
formal Evidence object exists at this stage, Claim Candidates use
`evidence_candidate_refs`; they do not use `supporting_evidence`.

## Commands

```bash
python -m scripts.search_claim_candidate_cli status --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001
python -m scripts.search_claim_candidate_cli plan-generation --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --packet-id web_claim_candidate_packet_search_demo_001
python -m scripts.search_claim_candidate_cli generate-candidates --root . --evidence-packet-id web_evidence_candidate_packet_search_demo_001 --packet-id web_claim_candidate_packet_search_demo_001 --confirm-generation
python -m scripts.search_claim_candidate_cli verify-packet --root . --packet-id web_claim_candidate_packet_search_demo_001
```

Status and planning are read-only. Without `--confirm-generation`, generation
is blocked and no lifecycle packet or generation audit event is created.

## Candidate Boundary

The generated packet remains `Candidate Lifecycle` with candidate type
`web_claim_candidate`. Every entry requires validation, review, conversion,
and a future formal Evidence object before Claim conversion.

Explicit process wording may be preserved only as a normal
`source-explicit process-related` Claim Candidate. It retains its verbatim
excerpt, uses the safe source-explicit target relation, and carries a
`process_boundary` risk flag. It does not select or recommend a process and
cannot populate a BOM process field.

Generation never creates a Review Packet, formal Evidence, formal Claim, BOM
Item, Conflict, Unknown, or Gap. `next-commands` returns informational commands
marked `executed: false`.


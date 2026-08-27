# Operator-guided Evidence Candidate CLI

## Purpose

`scripts.search_evidence_candidate_cli` performs deterministic local matching
against one qualified cached webpage Source. It creates one candidate-only
Candidate Lifecycle packet after explicit operator confirmation.

An Evidence Candidate is not Evidence. It cannot directly support a Claim or
a BOM Item. Claim Candidate generation, review, conversion, Claim
qualification, and BOM integration remain separate stages.

## Planning And Extraction

Planning requires an explicit qualified Source ID, a new packet ID, and one or
more target terms. It validates the linked cache metadata, content path, and
SHA-256 without writing a packet.

```bash
python -m scripts.search_evidence_candidate_cli status --root . --source-id source_web_search_registration_demo_001
python -m scripts.search_evidence_candidate_cli plan-extraction --root . --source-id source_web_search_registration_demo_001 --packet-id web_evidence_candidate_packet_search_demo_001 --target-term housing --target-term material
python -m scripts.search_evidence_candidate_cli extract-candidates --root . --source-id source_web_search_registration_demo_001 --packet-id web_evidence_candidate_packet_search_demo_001 --target-term housing --target-term material --confirm-extraction
python -m scripts.search_evidence_candidate_cli verify-packet --root . --packet-id web_evidence_candidate_packet_search_demo_001
```

Without `--confirm-extraction`, no Candidate Lifecycle packet or extraction
audit event is created. The confirmed command delegates to the existing
deterministic local extractor.

## Verbatim And Location-preserving Output

Each selected line is copied verbatim from cached content. Every candidate
records its Source, cache artifact, content path, SHA-256, and line location.
Candidates remain unreviewed and explicitly require validation, review, and
conversion. Search snippets and URLs are discovery metadata and are never used
as Evidence excerpts.

The CLI creates no extracted artifact and no formal Evidence, Claim Candidate,
Claim, BOM, Conflict, Unknown, Gap, or Review object. Generated reports under
`views/` summarize execution but are not source of truth.


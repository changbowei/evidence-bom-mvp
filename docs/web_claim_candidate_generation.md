# Web Claim Candidate Generation

Codex Step 33 creates Claim Candidate packets from validated Web Evidence Candidate packets.

A Claim Candidate is not a Claim. An Evidence Candidate is not Evidence. Claim Candidates cannot directly support BOM Items and cannot become BOM truth without later validation, structured review, and conversion through existing object modules.

## Inputs

The generator reads `stores/lifecycle/` packets with:

- `object_type: Candidate Lifecycle`
- `candidate_type: web_evidence_candidate`
- candidate entries with `candidate_object_type: Evidence Candidate`
- verbatim excerpt text and source location
- required validation, review, and conversion flags

Invalid Evidence Candidate packets are rejected.

## Deterministic Mapping

Generation is local and deterministic. It does not call AI, fetch URLs, search the web, summarize documents, or infer missing values.

Allowed explicit mappings include:

- item existence, when the excerpt says the device includes or contains an item
- material, when the excerpt explicitly says an item material is a value
- source-explicit process-related wording, when the excerpt explicitly states wording such as an item being molded, cast, stamped, welded, machined, or extruded

Material grade, composition, preferred claims, and final BOM rows are not inferred.

## Process Boundary

Source-explicit process wording may be preserved only as a normal Claim Candidate with `proposed_claim_type: source-explicit process-related`.

It must not become process selection, process recommendation, feasibility assessment, process entity, BOM field, or final truth. The candidate carries a `process_boundary` risk flag and still requires review and conversion.

## Storage

Claim Candidate packets are written under `stores/lifecycle/` with `candidate_type: web_claim_candidate`.

Candidates use `evidence_candidate_refs`, not `supporting_evidence`, because no Evidence object exists yet.

## Validation

Run:

```bash
python -m scripts.web_claim_candidate_generator claim-candidate-check --root .
```

Validation rejects candidates that claim to be Claims, use Evidence object support fields, claim direct BOM support, create BOM output, claim truth authority, or cross process-boundary guardrails.

## Review Planning

Step 34 creates structured Review Packets that pair Claim Candidates with their
referenced Evidence Candidates. These Review Packets preserve source excerpts,
source locations, candidate Claim statements, and risk flags, but they do not
convert candidates, apply review decisions, create Evidence, create Claims, or
integrate BOM Items.

## Deferred Work

Structured decision application and conversion through existing Evidence and
Claim modules remain deferred to later steps. Step 33 does not create Evidence,
Claims, BOM Items, Review objects, Conflicts, Unknowns, Gaps, or extracted
artifacts.

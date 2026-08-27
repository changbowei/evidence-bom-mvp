# Web Evidence Candidate Extraction

Codex Step 32 extracts local, deterministic Evidence Candidate packets from qualified cached Web Sources.

An Evidence Candidate is not Evidence. Cached web content is Source content, not Evidence. Candidate excerpts require later deterministic validation, structured review, and conversion before an Evidence object can exist.

## Inputs

The extractor only reads registered web Sources that are:

- cached
- provenance captured
- qualified for Evidence candidate extraction
- linked to a latest cache artifact
- still not extracted into Evidence

The extractor reads the cached local file under `sources/web_cache/`. It does not fetch URLs, perform search, call AI providers, or inspect remote pages.

## Extraction Behavior

Extraction is line-based and deterministic. Optional local hints such as `target_terms`, `item_keywords`, or `material_keywords` select cached-content lines containing those terms.

Every candidate excerpt records:

- Source id
- cache artifact id
- cached content path
- content hash
- line start and line end
- verbatim excerpt text

The excerpt must be found verbatim in the cached content and the stored hash must match the cached artifact metadata.

## Candidate Packet Boundary

Packets are written under `stores/lifecycle/` with `object_type: Candidate Lifecycle` and `candidate_type: web_evidence_candidate`.

The extractor does not create:

- Evidence objects
- Claim objects
- BOM Items
- Conflict, Unknown, Gap, or Review objects
- extracted artifacts

Evidence Candidates cannot directly support Claims or BOM Items. Conversion is deferred to later steps.

## Validation

Run:

```bash
python -m scripts.web_evidence_candidate_extractor evidence-candidate-check --root .
```

Validation rejects candidates that are not candidate-only, candidates whose excerpts are not verbatim cached content, candidates with mismatched content hashes, and candidates that attempt to cross the Source to Evidence to Claim to BOM boundary.

## Deferred Work

Step 33 may generate Claim Candidates from validated Evidence Candidates.
Those Claim Candidates remain lifecycle packets only. Confirmed Evidence
creation and Claim conversion remain later guarded workflows.

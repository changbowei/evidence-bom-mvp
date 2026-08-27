# Web Claim Qualification Plan

Codex Step 36 was planning only. Codex Step 38 implements the qualification
gate. Converted web Claim is not automatically qualified.

Future qualification of a web-derived Claim requires:

- valid converted Claim object
- valid converted Evidence object
- Claim `supporting_evidence` points to real Evidence object, not Evidence Candidate
- Evidence traces to qualified cached Web Source
- `review_decision_id` exists
- conversion application is valid
- no forbidden process-selection fields
- no `source_of_truth: true`
- no `reliability_score`
- non-empty qualification rationale

Claim supporting_evidence points to real Evidence object, not Evidence
Candidate. review_decision_id exists on the converted Claim. no
reliability_score may appear in qualification records.

Step 38 provides this gate for reviewed converted web Claims only. The gate
uses deterministic validation and audit before promoting any web-derived Claim.

Allowed future Claim statuses remain the existing Claim statuses, including
`candidate`, `review_required`, `qualified`, `accepted`, `rejected`,
`unresolved`, `decomposed`, and `superseded`. A future qualification workflow
must use deterministic validation and audit before promoting any web-derived
Claim.

Rejected, deferred, and unreviewed candidates cannot qualify. A Review Packet
or Review Decision alone is not enough; conversion output and support links
must be valid.

Source-explicit process-related Claims may remain normal Claims. They cannot
qualify for BOM process fields and cannot become selected process, recommended
process, manufacturing feasibility, process selection, process recommendation,
or process entity outputs.

Step 38 qualification does not create BOM Items and does not perform BOM
integration. BOM integration remains deferred to Step 39.

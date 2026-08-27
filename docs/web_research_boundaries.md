# Web Research Boundaries

Web-assisted research must preserve the existing Evidence BOM guardrails.

Required boundaries:

- no direct web-to-BOM
- no search-result-to-Claim
- no snippet-to-Claim unless the snippet is captured as Source content with
  provenance and qualified
- no direct Evidence-to-BOM
- no unqualified Source to Evidence
- generated views are not source of truth
- no manufacturing process selection
- no reliability_score
- no hidden Preferred Claim
- no Conflict deletion
- no Unknown suppression
- no official complete BOM claim

## Allowed Examples

- A search result is stored as a Web Source Candidate for later qualification.
- A qualified cached webpage can produce an Evidence candidate.
- An Evidence candidate can support a Claim candidate after validation.
- A reviewed Claim can support BOM Item integration through existing modules.

## Forbidden Examples

- A search result summary directly becomes a BOM row.
- An AI answer creates a final BOM.
- A webpage says injection molded, and the system writes a selected process.
- Conflicting web sources are resolved silently.

Conflicts, Unknown Values, Gaps, review status, applicability limits, and audit
history must remain visible in generated views and reports.

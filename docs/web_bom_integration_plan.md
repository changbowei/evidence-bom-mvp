# Web BOM Integration Plan

Codex Step 36 does not implement BOM integration. Codex Step 38 qualifies
reviewed converted web Claims behind a gate, but still does not implement BOM
integration. This document defines boundaries for a future deterministic
integration step.

Required boundaries:

- no candidate-to-BOM
- no Evidence-to-BOM
- no unqualified Claim-to-BOM
- qualified web Claim is not automatically integrated into BOM
- BOM integration requires qualified Claims
- BOM Item must preserve `supporting_claims`
- BOM Item must not directly link to Evidence Candidate
- generated BOM views are not source of truth
- BOM integration must be deterministic and audited

Future web-derived BOM Items must remain evidence-backed and
`ready_with_limitations` unless later completeness work proves otherwise.

Candidate packets, Evidence Candidates, Claim Candidates, Review Packets,
Review Decisions, and converted candidate Claims cannot directly create BOM
Items. A future integration step must call the existing BOM integration path
only after Claim qualification and validation pass.

After Step 38, qualified web Claims are possible, but they are not
automatically integrated into BOM. Step 39 must provide a separate integration
gate before any web-derived Claim can support a BOM Item.

Step 39A implements the first part of that gate as a dry-run. It can group
qualified item and material Claims into proposed future BOM Item plans, but it
does not write `stores/bom/`, does not mark BOM integration performed, and does
not create Conflict, Unknown, or Gap objects. Actual controlled web BOM
integration remains deferred to Step 39B.

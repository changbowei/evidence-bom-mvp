# Readiness Report

The Readiness Report summarizes whether the current Evidence BOM MVP state is
ready, ready with limitations, or blocked.

Readiness depends on existing outputs and guardrails:

- policy validation
- deterministic validation
- expected checks
- Audit Replay
- generated views
- release gates
- downstream handoff gates

`ready_with_limitations` is valid when uncertainty is explicit. For example,
Unknown Values, Gap Reports, material uncertainty, incomplete fixture gold data,
or an early foundation-stage repository can be acceptable limitations when
policy, validation, expected checks, Audit Replay, and view consistency all
pass.

`blocked` is required when validation fails, Audit Replay fails, expected checks
fail, required generated views are missing or claim truth authority, uncertainty
is hidden, or policy boundaries fail.

The Readiness Report does not create or repair Source, Evidence, Claim, BOM
Item, Conflict, Unknown / Gap, Review, or Lifecycle objects. It writes only
readiness report files and one append-only Audit Event.

Downstream handoff must preserve material uncertainty, explicit limitations,
Audit traceability, and the manufacturing process boundary.

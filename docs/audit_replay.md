# Audit Replay

Audit Replay reconstructs Evidence BOM formation from Audit Events and checks
current object stores against the replay-critical guardrails.

Audit Replay is not a debug log viewer. It treats Audit Trail as append-only
conceptual history and reports the ordered sequence of object transitions,
including Source, extraction artifact, Evidence, Claim, BOM Item, material,
Unknown Value, Gap Report, review, view, and expected check events when those
events are present.

Replay checks Source → Evidence → Claim → BOM Item traceability. It detects
missing support, invalid Audit Events, hidden or blank Unknowns, unsupported
material, incomplete Gap Reports, incomplete structured Review objects,
incomplete Candidate Lifecycle transitions, and generated view truth-authority
issues through the existing validators.

Audit Replay writes replay reports only:

```text
views/audit_replay_report.json
views/audit_replay_report.md
```

Running replay may append one Audit Event for the replay report. It does not
modify Source, Evidence, Claim, BOM Item, Conflict, Unknown / Gap, Review, or
Lifecycle objects.

Replay failure blocks future readiness work until the underlying objects or
Audit Events are corrected through the supported object workflows.

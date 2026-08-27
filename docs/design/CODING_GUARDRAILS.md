# Coding Guardrails

This file is the implementation checklist for the Evidence BOM MVP.

Codex CLI and human developers must keep these rules intact.

---

## 1. Core Separation

The system must preserve:

```text
Source → Evidence → Claim → BOM Item
```

### Required

- Source Store exists separately.
- Evidence Store exists separately.
- Claim Store exists separately.
- BOM Knowledge Store exists separately.
- BOM Item fields are supported by Claims.
- Claims are supported by Evidence or inference justification.

### Forbidden

- Source directly creates BOM Item.
- Evidence directly updates BOM Item.
- Claim is stored as BOM Item.
- Citation text is treated as Evidence.
- BOM table becomes source of truth.

---

## 2. BOM Table Rule

A BOM table is a generated view only.

It must be generated from object stores and must not be edited as truth.

### Required

- Generated views live under `views/`.
- Store data lives under `stores/`.
- Any correction targets an underlying object.
- View generation must not hide uncertainty.

### Forbidden

- Editable BOM table as canonical data.
- Single spreadsheet source of truth.
- Manual row edits that bypass Claim / Evidence / Audit.

---

## 3. Claim Rules

### Required

Every Claim must have:

- claim statement
- claim type
- target object
- target field or relation
- claim value
- applicability
- supporting Evidence or inference justification
- status

### Forbidden

- Claim without Evidence
- summary-as-Claim
- background-as-Claim
- non-atomic Claim accepted as-is
- source-explicit process-related Claim becoming selected process

---

## 4. Evidence Rules

### Required

Every Evidence object must have:

- Source reference
- Source Location
- modality
- directness
- quality
- extracted content or region description
- supported Claim link when used

### Forbidden

- citation-only Evidence
- Evidence treated as Claim
- Evidence treated as final truth
- Evidence directly supporting BOM Item

---

## 5. BOM Item Rules

### Required

Every BOM Item must have:

- item identity
- item name or Unknown
- item status
- item role
- derivation mode
- applicability
- supporting Claims
- material field group or Material Unknown Value
- audit references for state changes

### Forbidden

- BOM Item without supporting Claim
- Confirmed Item without Evidence or Human Review
- Inferred Item shown as Confirmed Item
- Candidate Item silently promoted
- Rejected Item deleted from Audit Trail

---

## 6. Unknown / Gap Rules

### Required

Unknown Value must be explicit and typed.

Unknown reason examples:

- unknown
- not applicable
- conflicting
- unreadable
- not found
- not yet reviewed
- version dependent
- source insufficient

Gap Report must link to the missing item, field, Evidence, Conflict, Unknown Value, applicability, or Source coverage issue.

### Forbidden

- blank unknown
- unknown treated as not applicable without reason
- Gap replacing Unknown
- Gap replacing Conflict
- Gap manually filled without resolving underlying objects

---

## 7. Conflict Rules

### Required

Conflict must preserve:

- all Conflicting Claims
- Evidence for each Claim
- conflicting values
- applicability comparison
- Preferred Claim, if any
- Resolution Rationale, if any

### Forbidden

- deleting non-preferred Claims
- Preferred Claim without Resolution Rationale
- Preferred Claim treated as final truth
- conflict hidden inside a single field value

---

## 8. Confidence / Evidence Strength / Source Authority Rules

These are separate concepts.

| Concept | Meaning |
|---|---|
| Confidence | Belief that a Claim, BOM Item, or field value is correct. |
| Evidence Strength | How strongly Evidence supports a Claim. |
| Source Authority | How authoritative a Source is for a claim type and context. |

### Forbidden

- `reliability_score`
- `truth_score`
- `proof_score`
- `source_confidence`
- `evidence_confidence`
- one global score that replaces all three

---

## 9. Material Rules

Material is required-but-may-be-unknown.

### Required

Every BOM Item must have:

- material category or Unknown
- material name or Unknown
- material grade / alloy / polymer type or Unknown when relevant
- composition if known
- coating / surface finish if known
- material Confidence
- material Applicability
- material Claim / Evidence / Review support when known
- Material Unknown / Conflict / Gap links when unresolved

### Forbidden

- material as optional annotation
- material blank
- material known without Claim / Evidence / Review
- material from appearance alone as confirmed
- grade inferred from generic material name
- coating treated as base material
- material used to select manufacturing process

---

## 10. Manufacturing Process Boundary

BOM does not select manufacturing process.

### Allowed

Source-explicit process-related information may be saved as a Claim.

Example:

```text
Claim type: source-explicit process-related
Evidence: "injection molded ABS housing"
Applicability: prototype / production / unknown
```

### Forbidden

- selected manufacturing process inside BOM
- recommended process inside BOM
- manufacturing feasibility inside BOM
- AI-inferred manufacturing process as confirmed BOM data
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity
- Process Inference Agent

Forbidden field names include:

- `selected_process`
- `recommended_process`
- `manufacturing_feasibility`
- `process_selection`
- `process_recommendation`

---

## 11. Human Review Rules

Human Review is a structured object.

Every review decision must include:

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

### Forbidden

- free-text-only review
- reviewer directly edits BOM table as truth
- review without target
- review without reason
- review overwrites history

---

## 12. Audit Rules

Audit Trail is append-only conceptual history.

Required for:

- Source inclusion / exclusion
- Evidence creation / rejection
- Claim creation / rejection / revision
- Evidence-to-Claim support creation
- Claim-to-BOM Item integration
- BOM Item status change
- material field update
- Material Unknown / Conflict / Gap creation
- source-explicit process-related Claim creation
- Conflict creation / resolution
- Preferred Claim proposal
- Unknown Value creation / resolution
- Gap Report creation / resolution
- Human Review Decision
- Candidate Lifecycle transition
- Confidence change
- Applicability change
- View generation for release / evaluation
- rejected validation attempt

### Forbidden

- audit as debug log only
- overwriting audit entries
- final state without prior state
- untracked human override

---

## 13. Required Validators

The MVP must implement these validators before advanced AI extraction:

1. no Claim without Evidence
2. no Evidence directly to BOM Item
3. no BOM Item without supporting Claim
4. no Confirmed Item without Evidence or Human Review
5. no blank Unknown
6. material field group required for every BOM Item
7. no material known without material Claim / Evidence / Review
8. no selected_process / recommended_process / manufacturing_feasibility
9. no global reliability_score
10. no deleted Conflicting Claims
11. no Audit overwrite
12. BOM table is generated view only

---

## 14. Required First Tests

Initial tests must verify:

1. repository skeleton exists
2. object stores are separable
3. Source can be added and qualified
4. Evidence can be created with Source Location
5. Claim cannot exist without Evidence
6. BOM Item cannot exist without supporting Claim
7. Material field group exists for every BOM Item
8. Material Unknown is explicit
9. selected process field is rejected
10. Review Decision updates object state and audit
11. Audit replay reconstructs Source → Evidence → Claim → BOM Item
12. Evidence BOM view is generated from stores
13. expected_checks.md can be run
14. readiness report can be generated

---

## 15. Coding Rule

When in doubt, preserve object separation and auditability.

Do not optimize by collapsing concepts.

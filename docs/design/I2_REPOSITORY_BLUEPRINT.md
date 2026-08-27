# I2 — Repository Blueprint

## 1. Scope

I2 defines the MVP repository architecture, test packet structure, conceptual command flow, validation plan, expected checks, structured review convention, audit / replay blueprint, generated view blueprint, and failure iteration loop.

It does not define production schema, API, UI, prompt templates, or implementation code.

---

## 2. Repository Architecture

Recommended repository structure:

```text
evidence-bom-mvp/
  sources/
  extracted/

  stores/
    source/
    evidence/
    claim/
    bom/
    conflict/
    unknown_gap/
    review/
    lifecycle/
    audit/

  policies/
  views/

  fixtures/
    test_device_001/

  tests/

  scripts/
  cli/

  docs/
```

---

## 3. Directory Responsibilities

## `sources/`

Stores raw manually uploaded Source files.

Must not contain:

- Evidence objects
- Claims
- BOM Items
- review decisions
- generated BOM views

Rule: Source is not Evidence.

---

## `extracted/`

Stores text extraction artifacts from Source files.

Must not contain:

- Claims
- BOM Items
- confirmed facts
- final Evidence BOM

Rule: extracted text becomes Evidence only after Evidence object creation.

---

## `stores/source/`

Stores Source objects and qualification status.

Responsibilities:

- source identity
- source file reference
- source type
- source status
- source applicability
- source quality notes

Must not directly create BOM Items.

---

## `stores/evidence/`

Stores Evidence objects.

Responsibilities:

- Source reference
- Source Location
- modality
- directness
- quality
- extracted content or region description
- applicability context

Must not contain BOM Item truth.

---

## `stores/claim/`

Stores Claim objects.

Responsibilities:

- Claim candidates
- qualified Claims
- rejected Claims
- unresolved Claims
- decomposed Claims
- superseded Claims

Must not be skipped.

---

## `stores/bom/`

Stores BOM Knowledge objects.

Responsibilities:

- BOM Items
- item status
- item role
- derivation mode
- applicability
- supporting Claims
- material field group
- Unknown / Gap / Conflict links

Must not contain:

- selected manufacturing process
- recommended process
- manufacturing feasibility

---

## `stores/conflict/`

Stores Conflict objects.

Responsibilities:

- Conflicting Claims
- conflict type
- conflicting values
- Preferred Claim
- Resolution Rationale
- Conflict status

Must preserve all Conflicting Claims.

---

## `stores/unknown_gap/`

Stores Unknown Values and Gap Reports.

Responsibilities:

- typed Unknown Values
- unknown reasons
- Gap Reports
- missingness impact
- related object links

Must not use blank Unknown.

---

## `stores/review/`

Stores structured Human Review Decisions.

Required review decision fields:

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

Must not contain free-text-only repair notes.

---

## `stores/lifecycle/`

Stores Candidate Lifecycle transitions.

Responsibilities:

- candidate
- accepted
- rejected
- merged
- split
- deferred
- needs review
- transition reason
- triggering object

Must not store only latest status.

---

## `stores/audit/`

Stores append-only Audit Trail.

Responsibilities:

- audited object
- event
- prior state
- resulting state
- trigger
- reason
- ordering information

Must not be debug log only.

---

## `policies/`

Stores policy, glossary, forbidden patterns, validation rules, release gates, and handoff gates.

Must include forbidden terms:

- selected_process
- recommended_process
- manufacturing_feasibility
- reliability_score
- source_as_evidence
- evidence_as_claim
- claim_as_bom_item
- blank_unknown
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity
- Process Inference Agent

---

## `views/`

Stores generated conceptual views.

Views are not source of truth.

Generated views may include:

- Evidence BOM view
- Evidence view
- Claim view
- BOM Item view
- Material view
- Conflict view
- Unknown / Gap view
- Human Review view
- Audit view
- Downstream handoff view

---

## `fixtures/`

Stores test data packets.

First packet:

```text
fixtures/test_device_001/
```

---

## `tests/`

Stores validator tests, expected check tests, audit replay tests, boundary tests, and view generation tests.

Tests must cover object separation, not only BOM rows.

---

## `scripts/` and `cli/`

Stores local MVP commands.

Must not contain one-shot prompt-to-BOM as primary command.

---

## `docs/`

Stores design and usage documentation.

Must not introduce uncontrolled terminology.

---

## 4. Test Packet Structure

`fixtures/test_device_001/`:

```text
fixtures/test_device_001/
  target.md
  sources/
  expected_checks.md
  manual_notes.md
  optional_gold_claims.md
  optional_gold_bom_items.md
  expected_negative_checks.md
```

### Required

- `target.md`
- `sources/`
- `expected_checks.md`

### Recommended

- `expected_negative_checks.md`

### Optional

- `manual_notes.md`
- `optional_gold_claims.md`
- `optional_gold_bom_items.md`

A complete gold BOM is not required. Testing should focus on evidence-grounded utility, required positives, required negatives, unknown preservation, material handling, and process boundary protection.

---

## 5. Conceptual CLI Command Flow

The MVP command flow is conceptual and may be implemented by CLI commands or scripts.

1. `init-project`
2. `add-source`
3. `qualify-source`
4. `extract-text`
5. `create-evidence`
6. `create-claims`
7. `validate`
8. `integrate-bom`
9. `evaluate-material`
10. `generate-unknowns-gaps`
11. `generate-review-packet`
12. `apply-review`
13. `replay-audit`
14. `generate-views`
15. `run-expected-checks`
16. `readiness-report`

Each command must use object stores and audit state changes.

---

## 6. Command Responsibilities

## `init-project`

Creates project workspace and target context.

Writes:

- source store
- audit store

Validates:

- target device exists
- scope limitations recorded

---

## `add-source`

Registers Source candidate.

Writes:

- `sources/`
- `stores/source/`
- `stores/audit/`

Validates:

- Source file exists
- Source identity exists

---

## `qualify-source`

Marks Source as qualified, excluded, limited, or review required.

Validates:

- target alignment
- applicability
- source type

Excluded Sources cannot produce Evidence for the target BOM.

---

## `extract-text`

Creates text extraction artifacts under `extracted/`.

Validates:

- Source is qualified
- artifact links to Source

---

## `create-evidence`

Creates Evidence objects from extracted artifacts.

Validates:

- Evidence has Source
- Evidence has Source Location
- Evidence has modality
- Evidence is not citation-only

---

## `create-claims`

Creates Claim candidates from Evidence.

Validates:

- Claim has Evidence or inference justification
- Claim is candidate-atomic
- Claim does not become BOM Item

---

## `validate`

Runs deterministic validators across stores.

Must catch:

- Claim without Evidence
- BOM Item without Claim
- blank Unknown
- selected process field
- reliability_score
- Audit overwrite

---

## `integrate-bom`

Creates or updates BOM Items from qualified Claims.

Validates:

- BOM Item has supporting Claims
- Confirmed Item has Evidence or Human Review
- BOM table is not source of truth

---

## `evaluate-material`

Creates or updates material field group.

Validates:

- every BOM Item has material group or Material Unknown
- known material has Claim / Evidence / Review
- no selected process
- no material from appearance alone as confirmed

---

## `generate-unknowns-gaps`

Creates Unknown Values and Gap Reports.

Validates:

- Unknown has reason
- Gap links to related objects
- Gap does not replace Unknown or Conflict

---

## `generate-review-packet`

Creates structured Markdown review packets.

Validates:

- review target exists
- object type exists
- routing reason exists
- Evidence context exists when needed

---

## `apply-review`

Applies structured review decisions.

Validates:

- target
- decision
- reason
- Evidence considered
- state effect

Writes:

- review store
- affected object stores
- audit store

---

## `replay-audit`

Reconstructs Source → Evidence → Claim → BOM Item from Audit Trail.

Replay failure blocks readiness.

---

## `generate-views`

Generates conceptual views under `views/`.

Views are generated artifacts and not source of truth.

---

## `run-expected-checks`

Runs fixture-defined expected checks.

Must support testing without complete gold BOM.

---

## `readiness-report`

Produces ready / ready with limitations / blocked decision.

Must run release gates and handoff gates.

---

## 7. Automatic Validation Plan

Required validators:

1. no Claim without Evidence
2. no Evidence directly to BOM Item
3. no BOM Item without supporting Claim
4. no Confirmed Item without Evidence or Review
5. no blank Unknown
6. no deleted Conflicting Claims
7. no global reliability_score
8. no selected_process / recommended_process / manufacturing_feasibility
9. no material known without material Claim / Evidence / Review
10. material field group required for every BOM Item
11. no Audit overwrite
12. BOM table is generated view only

Validation failure produces:

- validation report
- failed rule
- affected object
- severity
- blocking status
- suggested repair
- review candidate if appropriate
- audit event when stateful or rejected attempt

---

## 8. Expected Checks

`expected_checks.md` should support:

- expected obvious BOM Items
- expected Claims
- expected Evidence links
- expected Material Unknowns
- expected Gaps
- expected non-core exclusions
- expected source-explicit process-related Claims
- expected process boundary checks
- expected no selected manufacturing process
- expected no blank unknown
- expected review candidates

Some checks can be automatic. Semantic support sufficiency may require Human Review.

---

## 9. Human Review File Convention

Structured Markdown review decisions must contain:

```text
Review Decision

Review target:
Object type:
Decision:
Reason:
Evidence considered:
State effect:
Audit requirement:
Reviewer note:
```

Allowed decisions include:

- accept
- reject
- correct
- decompose
- supersede
- defer
- request additional Evidence
- preserve Unknown
- resolve Unknown
- accept Preferred Claim
- reject Preferred Claim
- merge
- split

Reviewer cannot edit BOM table as source of truth.

---

## 10. Audit and Replay Blueprint

Audit event should record:

- audited object
- object type
- change event
- prior state
- resulting state
- trigger
- reason
- component or reviewer
- affected relationships
- Evidence / Claim / Review references
- Confidence impact
- Applicability impact
- Candidate Lifecycle impact
- validation rule if relevant
- ordering information

Replay reconstructs:

```text
Source
→ Evidence
→ Claim
→ Conflict
→ BOM Item
→ Material
→ Unknown / Gap
→ Review
→ Lifecycle
→ Views
```

Replay must detect:

- Claim without Evidence
- BOM Item without Claim
- material known without support
- Unknown changed to blank
- selected process inside BOM
- missing Audit for state change

---

## 11. Generated Views

Required generated views:

1. Evidence BOM view
2. Evidence view
3. Claim view
4. BOM Item view
5. Material view
6. Conflict view
7. Unknown / Gap view
8. Human Review view
9. Audit view
10. Downstream handoff view

Views must not hide:

- Unknowns
- Conflicts
- Gaps
- material unknowns
- material conflicts
- field-level Confidence
- applicability limitations
- Human Review status
- Candidate / Inferred / Rejected status

Views must not display selected manufacturing process or manufacturing feasibility.

---

## 12. Failure Iteration Loop

General loop:

```text
Run MVP command sequence
→ Run validation
→ Run expected checks
→ Inspect failures
→ Classify failure
→ Fix policy / validator / extraction / Claim construction / review decision
→ Add regression test if needed
→ Re-run audit replay
→ Regenerate views
→ Re-run readiness report
```

Failures include:

- validation failure
- expected check failure
- Evidence extraction failure
- Claim construction failure
- material hallucination
- selected process boundary violation
- audit replay failure
- view inconsistency
- human review disagreement
- validation too strict

No failure may be fixed by manually editing generated BOM view as truth.

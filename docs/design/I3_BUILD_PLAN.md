# I3 — MVP Implementation Specification and Build Plan

## 1. Scope

I3 turns the I2 repository blueprint into a pre-coding build plan.

It is concrete enough to hand to Codex CLI but still not code.

I3 does not:

- write complete code
- generate the full repo
- write prompt templates
- design production database schema
- design API endpoints
- design UI
- add selected manufacturing process field
- simplify the system into a single BOM table
- redefine PDMKAWI concepts

---

## 2. Fixed MVP Assumptions

The MVP is:

- local-first
- file-based object stores
- manual Source upload
- Text / PDF-first
- structured Markdown / CLI review
- deterministic validation
- append-only Audit
- generated conceptual views
- `test_device_001` as first controlled test packet

---

# 3. MVP Build Order

## Phase 1 — Repository skeleton

Goal: create repo directories and placeholder documentation.

Directories:

```text
sources/
extracted/
stores/source/
stores/evidence/
stores/claim/
stores/bom/
stores/conflict/
stores/unknown_gap/
stores/review/
stores/lifecycle/
stores/audit/
policies/
views/
fixtures/test_device_001/
tests/
scripts/
cli/
docs/
```

Minimum behavior:

- required directories exist
- README / docs state BOM table is generated view only
- no single BOM table source of truth

Tests:

- skeleton exists
- key store directories separate

Done condition:

- repo skeleton exists and passes structure check

---

## Phase 2 — Policy / Glossary / forbidden pattern files

Goal: create policies and forbidden pattern files.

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

Minimum behavior:

- policy loader can read terms
- forbidden pattern tests pass

Done condition:

- selected process and process ontology terms are blocked by policy

---

## Phase 3 — Minimal object store conventions

Goal: define local file conventions for object stores.

Stores:

- Source
- Evidence
- Claim
- BOM
- Conflict
- Unknown / Gap
- Review
- Lifecycle
- Audit

Minimum behavior:

- create, read, and list object files
- object type matches store
- no cross-store shortcut

Done condition:

- object stores are separable and empty stores validate

---

## Phase 4 — Audit event foundation

Goal: implement append-only Audit foundation before advanced logic.

Minimum Audit event fields:

- audited object
- event
- prior state
- resulting state
- trigger
- reason
- ordering information

Tests:

- audit append works
- overwrite rejected

Done condition:

- every later state-changing module can call Audit Recorder

---

## Phase 5 — Validation / guardrail foundation

Goal: implement first deterministic validators.

First validators:

1. no Claim without Evidence
2. no Evidence directly to BOM Item
3. no BOM Item without supporting Claim
4. no Confirmed Item without Evidence or Review
5. no blank Unknown
6. material field group required for every BOM Item
7. no material known without material Claim / Evidence / Review
8. no selected_process / recommended_process / manufacturing_feasibility
9. no global reliability_score
10. no deleted Conflicting Claims
11. no Audit overwrite
12. BOM table is generated view only

Done condition:

- validators run against empty and negative fixtures
- forbidden process fields fail validation

---

## Phase 6 — Source intake and source registry

Goal: support manual Source upload and Source qualification.

Commands:

- `add-source`
- `qualify-source`

Minimum Source fields:

- source identity
- file reference
- source type
- source status
- target device context
- applicability
- source quality note

Done condition:

- Source can be added, qualified, excluded, or limited
- excluded Source cannot produce Evidence

---

## Phase 7 — Text extraction artifact handling

Goal: support Text / PDF-first extraction artifacts.

Command:

- `extract-text`

Minimum behavior:

- source must be qualified
- extracted artifact links to Source
- failed extraction records limitation / unreadable status

Done condition:

- extracted text can feed Evidence creation

---

## Phase 8 — Evidence object creation

Goal: create Evidence objects from extracted content.

Command:

- `create-evidence`

Minimum Evidence fields:

- Evidence identity
- Source reference
- Source Location
- modality
- extracted content or region description
- directness
- quality
- status
- applicability context

Done condition:

- Evidence with Source Location exists
- citation-only Evidence fails

---

## Phase 9 — Claim object creation and validation

Goal: create Claim candidates from Evidence.

Commands:

- `create-claims`
- `validate`

Minimum Claim fields:

- Claim identity
- claim statement
- claim type
- target object
- target field or relation
- claim value
- applicability
- status
- supporting Evidence or inference justification

Done condition:

- Claim without Evidence fails
- qualified Claims can be used by BOM integration

---

## Phase 10 — BOM item integration

Goal: create BOM Items from qualified Claims.

Command:

- `integrate-bom`

Minimum BOM Item fields:

- BOM Item identity
- item name
- item status
- item role
- structural type
- derivation mode
- applicability
- supporting Claims
- material field group

Done condition:

- BOM Item without supporting Claim fails
- Confirmed Item without Evidence or Review fails

---

## Phase 11 — Material field group handling

Goal: create required-but-may-be-unknown material field group for every BOM Item.

Command:

- `evaluate-material`

Minimum material fields:

- material category
- material name
- material grade / alloy / polymer type
- material composition if known
- coating / surface finish if known
- material status
- material Confidence
- material applicability
- material Claim / Evidence / Review support
- Material Unknown / Conflict / Gap links

Done condition:

- every BOM Item has material group or Material Unknown
- unsupported material becomes Unknown
- selected process field fails validation

---

## Phase 12 — Unknown / Gap generation

Goal: create Unknown Values and Gap Reports.

Command:

- `generate-unknowns-gaps`

Minimum Unknown fields:

- unknown target
- affected field or relation
- unknown reason
- status
- related object links

Minimum Gap fields:

- gap target
- gap type
- missingness description
- impact
- status
- related objects

Done condition:

- no blank Unknown
- material unknown can create downstream-relevant Gap

---

## Phase 13 — Review file generation and application

Goal: generate and apply structured Markdown review decisions.

Commands:

- `generate-review-packet`
- `apply-review`

Review decision fields:

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

Done condition:

- structured review updates object state and Audit
- free-text-only review is rejected

---

## Phase 14 — View generation

Goal: generate conceptual views from stores.

Command:

- `generate-views`

First views:

- Evidence BOM view
- Evidence view
- Claim view
- BOM Item view
- Material view
- Unknown / Gap view
- Conflict view
- Review view
- Audit view
- Downstream handoff view

Done condition:

- views are generated from stores
- view edits do not affect stores
- views show uncertainty

---

## Phase 15 — Expected checks runner

Goal: run `expected_checks.md` and `expected_negative_checks.md`.

Command:

- `run-expected-checks`

Done condition:

- checks work without full gold BOM
- selected process negative check fails if violated
- material unknown expected checks can pass

---

## Phase 16 — Audit replay

Goal: reconstruct Evidence BOM formation.

Command:

- `replay-audit`

Replay must reconstruct:

- Source → Evidence
- Evidence → Claim
- Claim → BOM Item
- BOM Item → Material
- BOM Item → Unknown / Gap
- Review Decision → state change
- rejected validation attempts

Done condition:

- replay failure blocks readiness

---

## Phase 17 — Final readiness report

Goal: produce ready / ready with limitations / blocked.

Command:

- `readiness-report`

Must check:

- validation
- expected checks
- audit replay
- release gates
- downstream handoff gates

Done condition:

- readiness report generated with explicit reasons

---

# 4. Minimal Object File Conventions

These are conceptual file conventions, not formal JSON schema.

## Source object

Minimum:

- object type
- source identity
- file reference
- source type
- source status
- target device context
- applicability
- source quality note

Required links:

- raw file
- extracted artifacts
- Evidence

Forbidden:

- source_as_evidence
- source_as_claim
- source_as_truth

---

## Evidence object

Minimum:

- object type
- Evidence identity
- Source reference
- Source Location
- modality
- content or region description
- directness
- quality
- status
- applicability context

Required links:

- Source
- supported Claims when used

Forbidden:

- evidence_as_claim
- evidence_as_bom_item
- citation_only_as_evidence

---

## Claim object

Minimum:

- object type
- Claim identity
- claim statement
- claim type
- target object
- target field or relation
- claim value
- applicability
- status
- Confidence if available

Required links:

- supporting Evidence or inference justification
- related BOM Item if integrated
- Conflict if participating

Forbidden:

- claim_without_evidence
- claim_as_bom_item
- summary_as_claim
- selected_process_as_claim_result

---

## BOM Item object

Minimum:

- object type
- BOM Item identity
- item name
- item status
- item role
- structural type
- derivation mode
- applicability
- material field group

Required links:

- supporting Claims
- Unknown / Gap
- Conflict
- Human Review
- Candidate Lifecycle
- Audit

Forbidden:

- final_truth
- selected_process
- recommended_process
- manufacturing_feasibility
- item_without_claim

---

## Conflict object

Minimum:

- object type
- Conflict identity
- Conflict target
- Conflict type
- Conflict status
- conflicting values
- remaining uncertainty

Required links:

- all Conflicting Claims
- Preferred Claim if any
- Resolution Rationale if any
- Review Decision if any

Forbidden:

- delete_losing_claim
- preferred_claim_as_final_truth
- resolved_conflict_without_rationale

---

## Unknown Value object

Minimum:

- object type
- Unknown identity
- unknown target
- affected field or relation
- unknown reason
- status

Required links:

- related BOM Item / Claim / Conflict / Evidence
- Gap link if impact exists

Forbidden:

- blank_unknown
- unknown_as_not_applicable
- unknown_filled_by_guess

---

## Gap Report object

Minimum:

- object type
- Gap identity
- gap target
- gap type
- missingness description
- impact
- status

Required links:

- related Unknown
- related Conflict
- related BOM Item
- related Claim
- related Evidence / Source if applicable

Forbidden:

- gap_as_unknown_only
- gap_filled_by_hallucination
- gap_without_related_object

---

## Material field group

Minimum:

- material category
- material name
- material grade / alloy / polymer type
- material composition if known
- coating / surface finish if known
- material status
- material Confidence
- material applicability

Required links:

- material Claim
- material Evidence through Claim
- Material Unknown
- Material Conflict
- Material Gap
- Review Decision if any

Forbidden:

- material_without_evidence
- material_from_appearance_only_as_confirmed
- material_unknown_as_blank
- material_implies_selected_process

---

## Human Review Decision object

Minimum:

- object type
- review identity
- review target
- object type reviewed
- decision
- reason
- Evidence considered
- state effect

Required links:

- target object
- affected objects
- Audit event

Forbidden:

- free_text_only_review
- review_without_target
- review_without_reason
- human_override_without_evidence_context

---

## Candidate Lifecycle object

Minimum:

- object type
- lifecycle target
- current state
- previous state
- resulting state
- transition reason

Required links:

- triggering Claim / Evidence / Review
- Audit event

Forbidden:

- latest_status_only
- rejected_item_deleted
- merge_without_history

---

## Audit event object

Minimum:

- object type
- audited object
- event
- prior state
- resulting state
- trigger
- reason
- ordering information

Required links:

- changed object
- related Evidence / Claim / Review / validation rule if applicable

Forbidden:

- overwrite_history
- debug_log_only
- final_state_without_prior_state

---

## Policy / Glossary object

Minimum:

- policy name
- controlled terms
- forbidden patterns
- validation rules
- allowed statuses / decisions where relevant

Forbidden:

- uncontrolled synonym creation
- reliability_score
- selected_process
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity

---

## Generated View artifact

Minimum:

- view name
- generated from stores
- generation time/order
- included objects
- limitations

Forbidden:

- source-of-truth state
- editable BOM truth
- selected manufacturing process

---

# 5. First Validators

First validators in priority order:

1. no Claim without Evidence
2. no Evidence directly to BOM Item
3. no BOM Item without supporting Claim
4. no Confirmed Item without Evidence or Review
5. no blank Unknown
6. material field group required for every BOM Item
7. no material known without material Claim / Evidence / Review
8. no selected_process / recommended_process / manufacturing_feasibility
9. no global reliability_score
10. no deleted Conflicting Claims
11. no Audit overwrite
12. BOM table is generated view only

Each validator must specify:

- what it checks
- when it runs
- severity
- failure output
- whether it blocks release
- whether it creates review candidate
- required fixture

Critical validators block release.

---

# 6. First CLI Command Set

Required first CLI commands:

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

Each command must document:

- purpose
- input
- output
- stores read
- stores written
- validators triggered
- audit events created
- failure behavior
- minimal test

No command may read documents and directly output final BOM.

---

# 7. Test Fixture Plan

`fixtures/test_device_001/` first round requires:

1. `target.md`
2. `sources/`
3. `expected_checks.md`
4. `expected_negative_checks.md`

Second round may add:

1. `optional_gold_claims.md`
2. `optional_gold_bom_items.md`
3. `manual_notes.md`

First round expected checks should include:

- expected Source qualification
- expected Evidence link
- expected Claim
- expected BOM Item from Claim
- material field group exists
- Material Unknown when material not stated
- Gap for missing material / part number / quantity when applicable
- no blank Unknown
- expected review candidate
- no selected manufacturing process

---

# 8. Review Examples Needed

Required review examples:

1. accept Claim
2. reject Evidence
3. decompose Claim
4. preserve Unknown
5. resolve Material Unknown
6. reject material hallucination
7. accept source-explicit process-related Claim
8. reject selected manufacturing process attempt
9. accept / reject Preferred Claim
10. merge / split Candidate Item

Each example must specify:

- target object
- required context
- decision
- state effect
- audit event

---

# 9. Audit Replay Minimum

Replay must reconstruct:

1. Source → Evidence
2. Evidence → Claim
3. Claim → BOM Item
4. Claim → Conflict
5. BOM Item → Material
6. BOM Item → Unknown / Gap
7. Review Decision → state change
8. Candidate Lifecycle transition
9. rejected validation attempts
10. generated views

Replay must show rejected objects, material updates, and rejected selected process attempts.

Replay must flag:

- Claim without Evidence
- BOM Item without Claim
- Confirmed Item without Evidence / Review
- material known without support
- selected process inside BOM
- missing Audit for state change
- Unknown becoming blank

Audit replay failure blocks readiness.

---

# 10. First Generated Views

Required first views:

1. Evidence BOM view
2. Evidence view
3. Claim view
4. BOM Item view
5. Material view
6. Unknown / Gap view
7. Conflict view
8. Review view
9. Audit view
10. Downstream handoff view

Views are generated from stores and are not source of truth.

Views must show uncertainty and must not display selected manufacturing process.

---

# 11. MVP Acceptance Tests

Acceptance tests:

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
12. Evidence BOM view generated from stores
13. expected_checks.md can be run
14. readiness report can be generated

---

# 12. Codex CLI Handoff Plan

## First Codex CLI task

Codex CLI should first create:

1. repository skeleton
2. policy / glossary files
3. empty object store directories
4. `test_device_001` fixture skeleton
5. initial tests for directories and forbidden terms

Codex must not implement AI extraction first.

---

## Codex must not decide

Codex must not decide:

1. whether to collapse stores
2. whether to remove Claim Store
3. whether Evidence can be citation-only
4. whether BOM table can be source of truth
5. whether material is optional
6. whether selected process field exists
7. whether to add ProcessClaim / ProcessEvidence / ManufacturingProcessEntity
8. whether to use one giant agent
9. whether Human Review can be free-text only
10. whether Audit can be debug log
11. whether Unknown can be blank
12. whether reliability_score should exist
13. whether to skip deterministic validation

---

## Required order

1. repo skeleton
2. policy / glossary / forbidden patterns
3. minimal object store conventions
4. audit foundation
5. first validators
6. tests
7. only then extraction / Claim / BOM logic
8. only later AI candidate generation

---

## First Codex CLI prompt

```text
Create the initial local-first repository skeleton for the Evidence BOM MVP.

Requirements:
- Create the directory structure exactly as specified:
  sources/
  extracted/
  stores/source/
  stores/evidence/
  stores/claim/
  stores/bom/
  stores/conflict/
  stores/unknown_gap/
  stores/review/
  stores/lifecycle/
  stores/audit/
  policies/
  views/
  fixtures/test_device_001/
  tests/
  scripts/
  cli/
  docs/

- Add minimal placeholder documentation explaining:
  1. BOM table is a generated view, not source of truth.
  2. Source → Evidence → Claim → BOM Item separation is mandatory.
  3. Material is required-but-may-be-unknown.
  4. Source-explicit process-related information may only be represented as Claim.
  5. No selected_process, recommended_process, or manufacturing_feasibility field is allowed inside BOM.
  6. Audit Trail must be append-only conceptual history.

- Add initial policy / glossary files listing forbidden terms:
  selected_process
  recommended_process
  manufacturing_feasibility
  reliability_score
  source_as_evidence
  evidence_as_claim
  claim_as_bom_item
  blank_unknown
  ProcessClaim
  ProcessEvidence
  ManufacturingProcessEntity
  Process Inference Agent

- Add fixture skeleton:
  fixtures/test_device_001/target.md
  fixtures/test_device_001/sources/
  fixtures/test_device_001/expected_checks.md
  fixtures/test_device_001/expected_negative_checks.md
  fixtures/test_device_001/manual_notes.md

- Add initial tests that verify:
  1. required directories exist
  2. forbidden policy terms are present
  3. no generated BOM table file is treated as source of truth
  4. stores/source, stores/evidence, stores/claim, and stores/bom exist separately

Do not implement AI extraction.
Do not create a one-shot prompt-to-BOM command.
Do not create a database schema.
Do not create an API.
Do not create UI.
Do not add selected manufacturing process fields.
Do not collapse the system into a single BOM table.
```

---

# 13. Readiness

Ready for coding.

Coding must begin with skeleton, policies, store separation, fixture skeleton, audit foundation, and validator tests before advanced extraction.

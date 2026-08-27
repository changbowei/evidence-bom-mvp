# PDMKAWI Full Design Archive — Evidence BOM Construction System

This archive summarizes the complete PDMKAWI design history and the key accepted decisions for the Evidence BOM research system.

It is intentionally comprehensive enough to preserve design intent, but repo implementation should primarily follow:

- `AGENTS.md`
- `docs/design/CODING_GUARDRAILS.md`
- `docs/design/I1_IMPLEMENTATION_DECISIONS.md`
- `docs/design/I2_REPOSITORY_BLUEPRINT.md`
- `docs/design/I3_BUILD_PLAN.md`

---

# 0. System Identity

The system is an:

> Evidence-first, uncertainty-aware, version-aware, human-verifiable Evidence BOM construction system.

It transforms unstructured and semi-structured technical material into a traceable, auditable, replayable Evidence BOM.

Input examples:

- datasheet
- manual
- service manual
- paper
- product documentation
- PDF text
- table
- image
- schematic
- exploded view
- PCB photo

MVP input scope:

- manual upload
- text / PDF-first
- controlled test packet `test_device_001`

Output is not a claimed complete official BOM.  
Output is an Evidence BOM with:

- BOM Items
- supporting Claims
- Evidence links
- Unknown Values
- Conflicts
- Gap Reports
- Material field group
- Human Review Decisions
- Candidate Lifecycle
- Audit Trail
- generated conceptual views

---

# 1. P — Problem Definition

## 1.1 Core challenge

The problem is not simply “extract a parts list.”

The core challenge is:

> From incomplete, heterogeneous, unstructured, and sometimes conflicting technical Sources, construct a structured, evidence-grounded, uncertainty-aware representation of a device’s material composition and item hierarchy.

Key difficulties:

1. Sources are not written as complete BOMs.
2. Device composition is hierarchical.
3. Same item may have many names.
4. Information may be implicit, missing, or conflicting.
5. Tool / accessory / external equipment may be mentioned but not part of core BOM.
6. Every output must be traceable and reviewable.

---

## 1.2 System input

Inputs include:

- datasheets
- user manuals
- service manuals
- installation manuals
- papers
- technical reports
- application notes
- images
- exploded views
- schematics
- tables embedded in PDFs
- partial BOMs, if available

---

## 1.3 System output

The output is:

> A structured, traceable, confidence-aware Evidence BOM.

It should answer:

- what items compose the device
- what each item is
- what quantity is known
- where the evidence came from
- what is unknown
- what is conflicting
- what requires review
- which version/configuration the claim applies to

---

## 1.4 Non-goals

The system does not:

- guarantee complete true BOM from incomplete Sources
- replace engineering approval
- automatically decide substitute parts
- perform procurement optimization
- perform manufacturing process selection
- infer full design from appearance
- place every mentioned object into core BOM
- ignore version / configuration differences

---

## 1.5 AI problem class

The problem is hybrid:

- information extraction
- retrieval
- entity resolution
- reasoning
- multimodal understanding
- knowledge representation
- human verification

---

# 2. D — Design Baseline

## 2.1 Accepted design stance

The system is:

> Evidence-first, uncertainty-aware, version-aware, human-verifiable, replayable.

It is not:

> An automatic truth generator or complete BOM generator.

---

## 2.2 Key accepted decisions

1. Core output is Evidence BOM / Research BOM.
2. Partial BOM is allowed with explicit gaps.
3. Limited inference is allowed but must remain separated from confirmed facts.
4. Every BOM Item requires Evidence or inference justification.
5. Evidence can be multimodal but must be qualified.
6. Evidence operates at Claim level.
7. Confidence is field-level and reason-coded.
8. Conflicts are preserved.
9. Source Authority is contextual.
10. BOM is version-aware and configuration-aware.
11. Human Review is exception-based plus final approval gate.
12. Entity identity must preserve unresolved state.
13. BOM is hierarchical but depth is evidence-dependent.
14. Non-core objects must be role-labeled.
15. Unknown is typed and explicit.
16. Visual Evidence must preserve quality, directness, uncertainty.
17. Claim and BOM Item are separated.
18. Output is multi-view.
19. Success is evidence-grounded utility.
20. Substitute relations require explicit support or review.
21. Candidate lifecycle is preserved.

---

## 2.3 System constitution

1. Evidence before inference.
2. Unknown must not be hallucinated.
3. Inferred items must never be presented as confirmed.
4. Every BOM Item must have Evidence or inference justification.
5. Claim and BOM Item must be separated.
6. Evidence must be multimodal but qualified.
7. Confidence must be field-aware.
8. Conflicts must be preserved before resolution.
9. Version applicability must be explicit.
10. Human Review is required for risk-bearing uncertainty.
11. Core BOM must be protected from contextual noise.
12. Hierarchy is required but depth is evidence-dependent.
13. Rejected and deferred candidates remain auditable.
14. Output is multi-view.
15. The system constructs knowledge; it does not generate unquestionable truth.

---

## 2.4 Terminology integrity

Single Source of Truth:

- Every concept has one official definition.
- Do not use uncontrolled synonyms.

Controlled distinctions:

| Official concept | Must not be confused with |
|---|---|
| Source | Evidence |
| Evidence | Citation, Claim |
| Claim | Evidence, BOM Item |
| BOM Item | Claim |
| Confidence | Evidence Strength, Source Authority |
| Unknown Value | blank, Gap |
| Gap Report | Unknown Value, Conflict |
| Conflict | Unknown Value |
| Module | Assembly |
| Component | physically indivisible truth |

---

# 3. M — Methodology

## 3.1 Methodology goal

Define how to construct and evaluate Evidence BOM without designing schema, architecture, workflow, prompt, or implementation.

---

## 3.2 Core principles

1. evidence-first
2. uncertainty-aware
3. claim-based construction
4. field-level confidence
5. conflict preservation
6. version-aware reasoning
7. human-verifiable output
8. no hallucinated completion

---

## 3.3 Claim methodology

A Claim is an atomic, reviewable statement.

Examples:

- item existence
- item identity
- quantity
- part number
- manufacturer
- specification
- parent-child relation
- item role
- applicability
- substitute relation
- material field
- Unknown Value
- Conflict relation
- source-explicit process-related statement

Claim is not Evidence.  
Claim is not BOM Item.

Claim must have Evidence or inference justification.

---

## 3.4 Evidence methodology

Evidence Strength depends on:

- directness
- specificity
- Source Authority
- modality
- location precision
- context match
- quality
- version match
- independence
- conflict status

Evidence supports Claim.  
Evidence does not directly support BOM Item.

---

## 3.5 Inference methodology

Allowed inference:

- evidence-supported
- bounded
- auditable
- status-preserving

Forbidden inference:

- open-ended completion
- similar-product transfer
- hallucinated part number
- hallucinated quantity
- universal applicability assumption
- substitute confirmation
- conflict suppression
- visual overreach
- tool/accessory contamination
- selected manufacturing process inside BOM

---

## 3.6 Confidence methodology

Confidence expresses belief in correctness of a Claim, BOM Item, or field value.

Confidence is not:

- Evidence Strength
- Source Authority
- Completeness
- source reliability
- truth score

Field-level Confidence is required for:

- item existence
- identity
- quantity
- part number
- manufacturer
- specification
- parent-child relation
- item role
- applicability
- material
- substitute relation
- Preferred Claim

---

## 3.7 Conflict methodology

Conflict is detected among Claims.

Conflict must preserve:

- all Conflicting Claims
- Evidence for each Claim
- conflicting values
- applicability comparison
- Preferred Claim, if any
- Resolution Rationale, if any
- remaining uncertainty
- Human Review Decision

---

## 3.8 Partial BOM and gap methodology

Partial BOM is acceptable when:

- gaps are explicit
- Unknowns are typed
- Conflicts are visible
- material unknowns are not hidden
- Completeness Indicator is not misleading

---

## 3.9 Human Review methodology

Human Review is structured verification, not manual cleanup.

It targets:

- Evidence
- Claim
- BOM Item
- Conflict
- Unknown Value
- Gap Report
- Material field
- Candidate Lifecycle
- source-explicit process-related Claim

Every decision requires target, decision, reason, Evidence considered, and Audit.

---

## 3.10 Evaluation design

Evaluation is object-level, not only final BOM row accuracy.

Evaluate:

- Claim correctness
- Claim relevance
- Evidence grounding
- Evidence Strength
- inference boundary
- Confidence calibration
- Conflict recall/precision
- Gap completeness
- material unknown preservation
- review disagreement
- Audit replayability

---

# 4. K — Knowledge Model

## 4.1 Core entities

1. Machine / Device
2. Source
3. Evidence
4. Claim
5. BOM Item
6. Module
7. Assembly
8. Subassembly
9. Component
10. Confidence
11. Evidence Strength
12. Source Authority
13. Conflict
14. Unknown Value
15. Gap Report
16. Completeness Indicator
17. Human Review Decision
18. Candidate Lifecycle
19. Audit Trail

---

## 4.2 Core relationships

1. Source contains Evidence.
2. Evidence has Source Location.
3. Evidence supports Claim.
4. Claim constructs or modifies BOM Item.
5. Claim may conflict with Claim.
6. Conflict contains Conflicting Claims.
7. Conflict may have Preferred Claim.
8. Preferred Claim requires Resolution Rationale.
9. BOM Item may have Unknown Value.
10. Gap Report references missing item / field / Evidence / Conflict / applicability.
11. Human Review Decision targets knowledge objects.
12. Human Review Decision updates Candidate Lifecycle.
13. Audit Trail records lifecycle changes.

---

## 4.3 BOM Item model

BOM Item is an integrated knowledge object supported by Claims.

It must preserve:

- identity
- item name
- structural type
- item role
- status
- derivation mode
- parent-child relation
- quantity
- manufacturer
- manufacturer part number
- specification
- material field group
- applicability
- supporting Claims
- field-level Confidence
- Unknown Values
- Conflicts
- Gap links
- Human Review Decisions
- Candidate Lifecycle
- Audit references

---

## 4.4 Material addendum

Material is required-but-may-be-unknown.

Every BOM Item must have material field group or Material Unknown Value.

Material fields include:

- material category
- material name
- material grade / alloy / polymer type
- material composition if known
- coating / surface finish if known
- material Evidence
- material Claim
- material Confidence
- material Unknown Value
- material Conflict
- material Gap link
- material Applicability

Material must not be:

- blank
- optional annotation
- inferred from appearance alone as confirmed
- used to select manufacturing process

---

## 4.5 Manufacturing process boundary

BOM does not select manufacturing process.

Allowed:

- Source-explicit process-related Claim

Forbidden:

- selected manufacturing process
- recommended process
- manufacturing feasibility
- process ranking
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity
- Process Inference Agent

Manufacturing process reasoning belongs to downstream Manufacturing Capability Analysis Extension.

---

## 4.6 K3 consistency rules

Key rules:

1. Confirmed Item cannot lack Evidence or Human Review confirmation.
2. Inferred Item cannot be presented as Confirmed Item.
3. Candidate Item cannot be silently promoted.
4. Rejected Item cannot be deleted from Audit Trail.
5. Evidence cannot support BOM Item directly.
6. Claim cannot exist without Evidence or inference justification.
7. Claim must remain atomic.
8. BOM Item must preserve supporting Claims.
9. Conflict cannot have Preferred Claim without Resolution Rationale.
10. Conflict cannot delete non-preferred Claims.
11. Unknown Value cannot be blank.
12. Unknown Value cannot be confused with not applicable.
13. Gap Report cannot replace Unknown Value or Conflict.
14. Confidence cannot be collapsed into Evidence Strength or Source Authority.
15. Applicability cannot default to universal.
16. Parent-child relation must be supported by Claim or Evidence.
17. Human Review Decision must have target and reason.
18. Audit Trail entries cannot be overwritten.
19. Material is required-but-may-be-unknown.
20. BOM must not contain selected manufacturing process.

---

# 5. A — Architecture

## 5.1 Architecture overview

Architecture uses hybrid layered architecture.

Layers:

1. Source Layer
2. Document / Multimodal Processing Layer
3. Evidence Layer / Evidence Store
4. Claim Layer / Claim Store
5. Evaluation Layer
6. BOM Knowledge Layer
7. Conflict Layer
8. Unknown Value / Gap Layer
9. Material Handling Layer
10. Human Review Layer
11. Audit Layer
12. Orchestration Layer
13. Conceptual View Layer
14. Downstream Manufacturing Capability Analysis Boundary

---

## 5.2 Why not single giant agent

Single giant agent risks:

- collapsing Evidence / Claim / BOM Item
- hiding Conflict
- filling Unknowns
- treating material guesses as confirmed
- turning source process mention into selected process
- bypassing Human Review
- losing Audit replayability

Architecture may use AI inside components, but AI outputs must be validated.

---

## 5.3 Component responsibilities

Components include:

- Source Manager
- Source Qualifier
- Document Parser / Multimodal Processor
- Evidence Extractor
- Evidence Evaluator
- Claim Constructor
- Claim Qualifier
- Claim Store
- Source Authority Evaluator
- Evidence Strength Evaluator
- Confidence Evaluator
- BOM Item Integrator
- Material Evaluator
- Conflict Detector
- Preferred Claim Proposer
- Unknown Value Manager
- Gap Report Generator
- Human Review Manager
- Candidate Lifecycle Manager
- Audit Recorder
- View Generator
- Policy-aware Orchestrator

---

## 5.4 Conceptual stores

Stores:

- Source Store
- Evidence Store
- Claim Store
- BOM Knowledge Store
- Conflict Store
- Unknown / Gap Store
- Human Review Store
- Candidate Lifecycle Store
- Audit Store
- Policy / Glossary Store
- View Generation Layer

Material field group lives inside BOM Knowledge Store, with links to material Claims, Evidence, Unknowns, Conflicts, and Gaps.

---

## 5.5 Data flow

```text
Source acquisition
→ Source qualification
→ Document / Multimodal processing
→ Evidence extraction
→ Evidence evaluation
→ Claim construction
→ Claim qualification
→ Conflict detection
→ BOM Item integration
→ Material field handling
→ Unknown Value generation
→ Gap Report generation
→ Human Review
→ Candidate Lifecycle / Confidence / Conflict / Gap updates
→ Audit Trail
→ Conceptual Views
```

---

## 5.6 Orchestrator

The Policy-aware Orchestrator coordinates, but does not own semantic truth.

It triggers:

- component execution
- validation checks
- Human Review routing
- Audit recording
- view generation

It must not directly decide truth or generate final BOM.

---

## 5.7 Architecture guardrails

1. no Evidence directly to BOM Item
2. no Claim without Evidence or inference justification
3. no BOM Item without supporting Claim
4. no Confirmed Item without Evidence or Human Review
5. no blank Unknown Value
6. no deleted Conflicting Claims
7. no global reliability_score
8. no selected manufacturing process inside BOM
9. no material without material Claim / Evidence / Unknown
10. no overwritten Audit Trail
11. no BOM table as source of truth

---

# 6. W — Workflow

## 6.1 Workflow foundation

Workflow operates on objects, not BOM rows.

Object types include:

- Source
- Evidence
- Claim
- BOM Item
- Conflict
- Preferred Claim
- Resolution Rationale
- Unknown Value
- Gap Report
- Material field group
- Material Unknown / Conflict / Gap
- source-explicit process-related Claim
- Candidate Item
- Candidate Lifecycle transition
- Human Review Decision
- Audit Trail entry
- Conceptual View

---

## 6.2 Workflow phases

1. Project / Target Device Setup
2. Source Intake
3. Source Qualification
4. Document / Multimodal Processing
5. Evidence Extraction
6. Evidence Evaluation
7. Claim Construction
8. Claim Qualification
9. Conflict Detection
10. BOM Item Integration
11. Material Field Handling
12. Unknown Value Generation
13. Gap Report Generation
14. Human Review Routing
15. Human Review Decision Processing
16. Candidate Lifecycle Update
17. Audit Recording
18. Conceptual View Generation
19. Final Evidence BOM Readiness Check
20. Downstream Manufacturing Capability Analysis Handoff

---

## 6.3 Human Review

Human Review must target K-defined objects.

Every Human Review Decision requires:

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

Reviewers may not directly edit BOM table as source of truth.

---

## 6.4 Final approval gate

Final approval is required when:

- Evidence BOM is formally released
- output is downstream-relevant
- high-impact items exist
- unresolved Conflicts exist
- material unknown affects downstream use
- source-explicit process-related Claims are included in handoff
- Candidate Items were promoted
- Inferred Items affect core BOM

Final approval must inspect:

- Evidence BOM view
- Evidence view
- Claim view
- Conflict view
- Unknown Value view
- Gap Report view
- Material view
- Human Review view
- Candidate Lifecycle view
- Audit view
- Completeness view
- Source-explicit process mention view, if relevant

---

## 6.5 Release gates

Evidence BOM release gates:

1. Traceability Gate
2. Evidence / Claim Support Gate
3. Conflict Visibility Gate
4. Unknown / Gap Explicitness Gate
5. Material Completeness / Unknown Gate
6. Human Review Completion / Deferral Gate
7. Audit Replayability Gate
8. Applicability Gate
9. Process Boundary Gate
10. View Consistency Gate

---

## 6.6 Downstream handoff gates

Downstream Manufacturing Capability Analysis handoff gates:

1. Material Field Presence Gate
2. Material Unknown / Conflict / Gap Gate
3. Source-explicit Process-related Claim Gate
4. No Selected Process Gate
5. Applicability Gate
6. Downstream Limitation Gate
7. Audit Reference Gate

Handoff may include uncertainty.  
Handoff must not include selected process, recommended process, or manufacturing feasibility.

---

# 7. I — Implementation

## 7.1 Implementation direction

Recommended MVP:

> Local-first, file-based, object-store research prototype with deterministic validation, structured Markdown / CLI review, append-only Audit, generated conceptual views, material required-but-may-be-unknown, source-explicit process-related Claims preserved as Claims, and no selected manufacturing process inside BOM.

---

## 7.2 MVP repository structure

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

## 7.3 Test packet

```text
fixtures/test_device_001/
  target.md
  sources/
  expected_checks.md
  expected_negative_checks.md
  manual_notes.md
  optional_gold_claims.md
  optional_gold_bom_items.md
```

Required first round:

- target.md
- sources/
- expected_checks.md
- expected_negative_checks.md

---

## 7.4 Conceptual command flow

1. init-project
2. add-source
3. qualify-source
4. extract-text
5. create-evidence
6. create-claims
7. validate
8. integrate-bom
9. evaluate-material
10. generate-unknowns-gaps
11. generate-review-packet
12. apply-review
13. replay-audit
14. generate-views
15. run-expected-checks
16. readiness-report

---

## 7.5 First validators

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

---

## 7.6 First generated views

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

Views are generated and never source of truth.

---

## 7.7 MVP acceptance tests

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

# 8. Codex CLI Working Rules

Codex must first create:

- repository skeleton
- policy / glossary files
- empty object stores
- fixture skeleton for test_device_001
- initial validation test scaffolding

Codex must not:

- implement AI extraction first
- create one-shot prompt-to-BOM
- remove Claim Store
- make BOM table source of truth
- add selected process field
- add ProcessClaim / ProcessEvidence / ManufacturingProcessEntity
- use Audit as debug log
- allow blank Unknown
- create global reliability_score

---

# 9. Hard Forbidden Patterns

The following are permanently forbidden:

- selected_process
- recommended_process
- manufacturing_feasibility
- reliability_score
- source_as_evidence
- evidence_as_claim
- claim_as_bom_item
- blank_unknown
- final_truth
- global_confidence_only
- material_from_appearance_only
- material_without_evidence
- process_without_evidence
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity
- Process Inference Agent
- one-shot prompt-to-BOM
- single BOM table source of truth
- audit as debug log
- unstructured manual review

---

# 10. Final Design Statement

The Evidence BOM system is ready for MVP implementation.

The first coding task is to create the local-first repository skeleton, policies, forbidden pattern files, empty stores, test fixture skeleton, and initial validation tests.

No advanced AI extraction should be implemented until object stores, validators, audit foundation, and guardrail tests exist.

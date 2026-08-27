# I1 — Implementation Design Decision Analysis

## 1. Implementation Problem Restatement

Implementation must turn the object-based Evidence BOM workflow into a running local-first research system that can preserve:

- Source
- Evidence
- Claim
- BOM Item
- Conflict
- Unknown Value
- Gap Report
- Material field group
- Human Review Decision
- Candidate Lifecycle
- Audit Trail

The implementation must not collapse the system into:

- a single BOM table
- a one-shot prompt-to-BOM tool
- a single giant agent
- citation-only Evidence
- unstructured spreadsheet repair

The implementation must preserve:

```text
Source → Evidence → Claim → BOM Item
```

---

## 2. Concepts Implementation Must Not Redefine

Implementation must not redefine:

- Evidence BOM
- Source
- Evidence
- Claim
- BOM Item
- Confidence
- Evidence Strength
- Source Authority
- Conflict
- Preferred Claim
- Resolution Rationale
- Unknown Value
- Gap Report
- Completeness Indicator
- Human Review Decision
- Candidate Lifecycle
- Audit Trail
- Applicability
- Item Role
- Material field group
- source-explicit process-related Claim
- Manufacturing Capability Analysis Extension boundary
- BOM table as generated view only
- no selected manufacturing process inside BOM
- no AI-inferred manufacturing process as confirmed BOM data
- object-based workflow
- structured Human Review
- append-only Audit Trail
- glossary-controlled terminology

---

## 3. Recommended MVP Boundary

### Include

The first MVP should include:

1. local-first prototype
2. manual Source upload
3. Text / PDF-first processing
4. file-based object stores
5. Source Store
6. Evidence Store
7. Claim Store
8. BOM Knowledge Store
9. Conflict / Unknown / Gap Store
10. Human Review Store
11. Candidate Lifecycle Store
12. Audit Store
13. Policy / Glossary Store
14. deterministic validators
15. generated conceptual views
16. material required-but-may-be-unknown
17. source-explicit process-related Claims
18. structured Markdown / CLI review
19. `test_device_001` as controlled test packet

### Exclude

The MVP should exclude:

1. full web search automation
2. full multimodal image / schematic reasoning
3. production UI
4. production database
5. API surface
6. manufacturing process selection
7. manufacturing feasibility
8. selected process field
9. ProcessClaim / ProcessEvidence / ManufacturingProcessEntity
10. Process Inference Agent
11. one-shot prompt-to-BOM
12. automatic substitution approval

---

## 4. Major Implementation Decisions

## I1-DD-01 — Local-first prototype vs server-based system

**Decision:** Start local-first.

**Why it matters:** The research MVP needs fast iteration, inspectable files, deterministic tests, and replayable audit before production infrastructure.

**Options:**

- local-first prototype
- server-based system
- hybrid local core with server later

**Recommended direction:** local-first MVP with architecture-compatible boundaries.

**Preserves:** object-based workflow, Audit replay, BOM table as generated view.

**Risk if wrong:** A premature server design may hide conceptual shortcuts; an oversimplified local prototype may become a BOM generator.

---

## I1-DD-02 — File-based stores vs database-backed stores

**Decision:** Start with file-based stores.

**Why it matters:** File-based stores are easier to inspect, version, test, and audit in a research prototype.

**Options:**

- file-based stores
- database-backed stores
- file-first then database
- dual-write

**Recommended direction:** file-based first with strict conceptual separation.

**Preserves:** Source / Evidence / Claim / BOM separation.

**Risk if wrong:** A single spreadsheet or single JSON file can collapse the Knowledge Model.

---

## I1-DD-03 — Relational vs graph vs hybrid database

**Decision:** Defer production database choice.

**Why it matters:** The Evidence BOM is graph-like, but the MVP should first prove object separation and replay.

**Options:**

- relational
- graph
- document store
- hybrid

**Recommended direction:** Prepare for hybrid later; do not lock MVP into production database.

**Preserves:** traceability and conceptual views.

**Risk if wrong:** A flat relational BOM table destroys Claims, Evidence, Conflicts, and Audit.

---

## I1-DD-04 — Source Store strategy

**Decision:** Use raw files plus Source registry plus extracted content artifacts.

**Preserves:** Source is a container, not Evidence.

**Risk if wrong:** Source may be treated as Evidence or BOM truth.

---

## I1-DD-05 — Evidence Store strategy

**Decision:** Implement independent Evidence Store.

**Required Evidence information:**

- Source reference
- Source Location
- modality
- directness
- quality
- content or region description
- applicability context

**Risk if wrong:** Citation-only Evidence prevents review and benchmark evaluation.

---

## I1-DD-06 — Claim Store strategy

**Decision:** Implement independent Claim Store.

**Why it matters:** Claims are first-class objects required for Conflict detection, BOM integration, review, and audit.

**Risk if wrong:** The system becomes prompt-generated BOM.

---

## I1-DD-07 — BOM Knowledge Store strategy

**Decision:** Implement BOM Knowledge Store with Claim links.

**Required:** BOM Items preserve supporting Claims, status, material field group, Unknown / Gap / Conflict links, and Audit references.

**Risk if wrong:** BOM Item fields become unsupported table cells.

---

## I1-DD-08 — Conflict / Unknown / Gap storage strategy

**Decision:** Keep them conceptually separate. MVP may store them in a shared `unknown_gap` area only if object types remain separate.

**Risk if wrong:** Unknown becomes blank, Conflict disappears, Gap becomes a TODO note.

---

## I1-DD-09 — Audit Trail strategy

**Decision:** Implement append-only conceptual Audit Store.

**Not allowed:** debug log as substitute.

**Risk if wrong:** No replayability and no way to detect hallucinated completion or boundary violations.

---

## I1-DD-10 — Policy / Glossary / Rule Store strategy

**Decision:** Implement Policy / Glossary Store plus validation rules.

**Must include forbidden terms:**

- selected_process
- recommended_process
- manufacturing_feasibility
- reliability_score
- ProcessClaim
- ProcessEvidence
- ManufacturingProcessEntity
- Process Inference Agent

---

## I1-DD-11 — Validation / Guardrail strategy

**Decision:** Implement deterministic validators.

**Rule:** AI proposes; validation disposes.

**Risk if wrong:** AI output becomes confirmed BOM.

---

## I1-DD-12 — Human Review strategy

**Decision:** Use structured Markdown / CLI review first.

**Required review fields:**

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

**Risk if wrong:** Human Review becomes spreadsheet repair.

---

## I1-DD-13 — Conceptual View generation strategy

**Decision:** Generate views from stores.

Views are never source of truth.

**Required views include:**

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

## I1-DD-14 — Codex CLI role

**Decision:** Codex CLI may implement only under fixed blueprint and guardrails.

Codex must not decide architecture, ontology, store separation, or process boundaries.

---

## I1-DD-15 — AI model usage boundaries

**Decision:** AI can propose candidates only.

Allowed:

- Evidence candidates
- Claim candidates
- material Claim candidates
- Conflict candidates
- Confidence suggestions

Forbidden:

- direct confirmed BOM generation
- selected manufacturing process
- manufacturing feasibility
- Process Inference Agent

---

## I1-DD-16 — Deterministic validation vs AI reasoning split

**Decision:** AI for proposal; deterministic validation for eligibility; Human Review for risk-bearing uncertainty.

---

## I1-DD-17 — Testing and benchmark strategy

**Decision:** Use combined testing:

- validator tests
- object-level fixtures
- audit replay tests
- expected checks
- negative boundary tests

Do not test only final BOM rows.

---

## I1-DD-18 — Downstream handoff representation

**Decision:** Generate downstream handoff view/package from stores.

It may include material uncertainty and source-explicit process-related Claims.

It must not include selected process, recommended process, or manufacturing feasibility.

---

## I1-DD-19 — Prevent selected manufacturing process from entering BOM

**Decision:** Use forbidden field validation plus rejected attempt audit.

Forbidden:

- selected_process
- recommended_process
- manufacturing_feasibility
- process_selection
- process_recommendation

---

## I1-DD-20 — Prevent single BOM table collapse

**Decision:** Separate object stores + generated views + validation guards.

BOM table is never canonical.

---

## 5. Implementation Principles

1. Data model first, prompts second.
2. BOM table is a generated view.
3. Source / Evidence / Claim / BOM Item stores remain separable.
4. Every semantic change is auditable.
5. AI proposes, validation disposes.
6. Human Review decisions are structured objects.
7. Unknown is explicit, never blank.
8. Conflict preserves all Claims.
9. Material is required-but-may-be-unknown.
10. No selected manufacturing process field.
11. Source-explicit process-related information remains Claim.
12. Deterministic guardrails are mandatory.
13. Views cannot write back as truth.
14. Implementation enforces glossary-controlled terminology.
15. MVP proves replayability before automation depth.

---

## 6. Recommended MVP Architecture

The recommended MVP is:

> A local-first, file-based, object-store research prototype with deterministic validation, structured Markdown / CLI review, append-only audit, generated conceptual views, and AI-assisted candidate generation only after validators exist.

Core modules:

1. Source intake
2. Source qualification
3. text extraction artifact handling
4. Evidence creation
5. Evidence evaluation
6. Claim creation
7. Claim qualification
8. BOM integration
9. Conflict detection
10. Unknown / Gap generation
11. Material evaluation
12. Human Review
13. Candidate Lifecycle
14. Audit recording
15. Validation / guardrail engine
16. View generation
17. Expected checks runner
18. Readiness report generator

---

## 7. Implementation Risk Register

| Risk | Cause | Consequence | Mitigation |
|---|---|---|---|
| single table collapse | Developer starts from BOM spreadsheet | Evidence / Claim / Audit disappear | Separate stores; generated views only |
| one giant agent | one-shot AI shortcut | semantic layers collapse | modular pipeline and validators |
| citation-only evidence | only page refs saved | no reviewable Evidence | Evidence Store with Source Location |
| missing Claim Store | Evidence goes to BOM | no Conflict / review support | independent Claim Store |
| audit as debug log | execution logging only | no replay | append-only semantic Audit |
| blank unknowns | missing fields empty | unknown reason lost | Unknown Value with reason |
| material optional annotation | material omitted | downstream unsafe | material required-but-may-be-unknown |
| selected process sneaks in | convenience field | violates boundary | forbidden field validator |
| spreadsheet review | reviewer edits view | unstructured repair | structured Human Review |
| prompt-only system | AI output as artifact | no audit or validation | data model first |
| terminology drift | new terms added | concept duplication | Policy / Glossary Store |
| no deterministic validation | AI self-check only | invalid states enter | validator engine |

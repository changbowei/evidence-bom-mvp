# AGENTS.md

## Purpose

This repository implements the local-first Evidence BOM MVP defined through the PDMKAWI design process.

Codex CLI and any coding assistant working in this repository must follow the design guardrails in:

1. `docs/design/CODING_GUARDRAILS.md`
2. `docs/design/I3_BUILD_PLAN.md`

Read both files before creating, changing, or deleting code, tests, stores, validators, review files, generated views, or documentation.

---

## Non-negotiable Concept Boundaries

Do **not** redefine the following concepts:

- Evidence BOM
- Source
- Evidence
- Claim
- BOM Item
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

Implementation may decide how to represent these concepts in local file-based stores, but it must not change their meaning.

---

## Mandatory Architecture Rules

### Source → Evidence → Claim → BOM Item separation is mandatory

The system must preserve this path:

```text
Source
  → Evidence
    → Claim
      → BOM Item
```

Forbidden shortcuts:

```text
Source → BOM Item
Evidence → BOM Item
Evidence = Claim
Claim = BOM Item
Citation = Evidence
```

### BOM table is generated view only

A BOM-like table may be generated under `views/`, but it is never the source of truth.

The source of truth is the object-based knowledge structure:

- Source Store
- Evidence Store
- Claim Store
- BOM Knowledge Store
- Conflict Store
- Unknown / Gap Store
- Review Store
- Candidate Lifecycle Store
- Audit Store

Do not implement any feature where editing a generated BOM table changes truth state directly.

---

## Material Rules

Material is **required-but-may-be-unknown** for every BOM Item.

Every BOM Item must have:

- a material field group, or
- an explicit Material Unknown Value with an unknown reason.

Do not treat material as an optional annotation.

Known material must be supported by:

- material Claim plus Evidence, or
- Human Review Decision with reason.

Forbidden:

- material inferred from appearance alone as confirmed
- material grade inferred from generic material name
- coating / surface finish treated as base material
- material blank instead of Unknown Value

---

## Manufacturing Process Boundary

BOM architecture does **not** include manufacturing process selection.

Source-explicit process-related information may be represented only as a Claim.

Allowed:

```text
Claim type: source-explicit process-related
Evidence: source phrase and Source Location
Applicability: explicit or unknown
```

Forbidden inside BOM:

- `selected_process`
- `recommended_process`
- `manufacturing_feasibility`
- selected manufacturing process
- recommended manufacturing process
- manufacturing route
- process ranking
- tooling recommendation

Do not add:

- `ProcessClaim`
- `ProcessEvidence`
- `ManufacturingProcessEntity`
- `Process Inference Agent`

Any AI-inferred manufacturing process must not become confirmed BOM data. Manufacturing process reasoning belongs to the downstream Manufacturing Capability Analysis Extension.

---

## Forbidden Terms and Shortcuts

Do not introduce:

- `reliability_score`
- `truth_score`
- `proof_score`
- `source_confidence`
- `evidence_confidence`
- `global_confidence_only`
- `blank_unknown`
- `final_truth`
- `selected_process`
- `recommended_process`
- `manufacturing_feasibility`
- `ProcessClaim`
- `ProcessEvidence`
- `ManufacturingProcessEntity`
- `Process Inference Agent`

Use the official concepts instead:

- Confidence
- Evidence Strength
- Source Authority
- Unknown Value
- Gap Report
- Human Review Decision
- Audit Trail

---

## AI Usage Rule

AI may propose candidates.

AI must not directly create confirmed BOM truth.

Allowed AI-assisted outputs:

- Evidence candidates
- Claim candidates
- material Claim candidates
- Conflict candidates
- Confidence suggestions
- review candidate suggestions

All AI outputs must pass deterministic validation before they affect knowledge state.

---

## No One-shot Prompt-to-BOM

Do not implement a command, script, or module that reads documents and directly outputs a final BOM.

Required flow:

```text
add-source
→ qualify-source
→ extract-text
→ create-evidence
→ create-claims
→ validate
→ integrate-bom
→ evaluate-material
→ generate-unknowns-gaps
→ generate-review-packet
→ apply-review
→ replay-audit
→ generate-views
→ readiness-report
```

---

## Tests and Validators Before Advanced AI Extraction

Before implementing advanced AI extraction, implement and test validators for:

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

Advanced extraction is allowed only after object stores, policy files, validators, audit foundation, and initial tests exist.

---

## Review Rule

Human Review must be structured.

Every review decision must include:

- review target
- object type
- decision
- reason
- Evidence considered
- state effect
- audit requirement

Human Review is not free-text spreadsheet repair.

---

## Audit Rule

Audit Trail is append-only conceptual history, not a debug log.

Every semantic state change must be auditable with:

- audited object
- event
- prior state
- resulting state
- trigger
- reason
- affected relationships
- ordering information

Do not overwrite audit history.

---

## First Coding Task

The first coding task should create the repository skeleton, policy / glossary files, empty object stores, fixture skeleton for `test_device_001`, and initial validation test scaffolding.

Do not implement AI extraction in the first task.

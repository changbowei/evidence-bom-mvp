# Web Claim Qualification Gate

Codex Step 38 qualifies reviewed, converted web-derived Claims only through a
structured qualification gate.

Converted web Claims are not automatically qualified. A Claim can pass the gate
only when it has reviewed conversion metadata, real converted Evidence support,
Source/cache/provenance traceability, validation compatibility, a reviewer, a
non-empty rationale, and append-only audit.

## Required Traceability

The gate requires:

- a converted `claim_web_*` Claim object
- `review_decision_id`
- `conversion_source` pointing back to a Claim Candidate
- `supporting_evidence` pointing to real Evidence objects, not Evidence Candidate ids
- converted web Evidence with Source Location and Review Decision traceability
- Evidence tracing to a registered web Source
- web Source `cache_status: cached`
- web Source `provenance_status: captured`
- web Source qualification for Evidence candidate extraction
- no truth-authority claim
- no BOM integration claim
- no reliability_score

## Decision And Application

Qualification decisions are stored under `stores/review/` as structured Review
Decision objects with `decision_type: web_claim_qualification_decision`.

Applying a decision may update accepted web Claim objects to `status:
qualified`, but the application remains qualification-only. It writes a Review
Application record and audits each Claim update.

Rejected and deferred Claims remain unqualified.

## BOM Boundary

Qualified web Claims still do not create BOM Items. They do not integrate BOM
Items, do not resolve Conflicts, do not close Unknown Values, and do not fill
Gap Reports.

BOM integration remains deferred to Step 39 and must use a separate
deterministic, reviewed, validated, and audited gate.

Step 39A provides a dry-run gate only. It may evaluate whether qualified web
Claims would be eligible for future BOM integration, but it still does not
create BOM Items or update Claim integration flags.

## Process Boundary

Source-explicit process-related web Claims may be qualified only as normal
Claims about source wording. They must remain process-boundary restricted and
not eligible for BOM integration.

They must not create selected process, recommended process, manufacturing
feasibility, manufacturing route, process ranking, ProcessClaim,
ProcessEvidence, ManufacturingProcessEntity, or BOM process fields.

## Commands

Build a qualification decision:

```bash
python -m scripts.web_claim_qualification_gate build-decision \
  --root . \
  --decision-id web_claim_qualification_decision_web_device_001_000001 \
  --claim-id claim_web_device_001_housing_exists \
  --claim-id claim_web_device_001_housing_material_abs \
  --claim-id claim_web_device_001_source_explicit_process_related \
  --rationale "Converted web Claims are supported by reviewed converted Evidence and captured cached Source provenance."
```

Apply a decision:

```bash
python -m scripts.web_claim_qualification_gate apply-decision \
  --root . \
  --decision-id web_claim_qualification_decision_web_device_001_000001
```

Validate gate state:

```bash
python -m scripts.web_claim_qualification_gate qualification-gate-check --root .
```

The gate report is written to:

- `views/web_claim_qualification_gate_report.json`
- `views/web_claim_qualification_gate_report.md`

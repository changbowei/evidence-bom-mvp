# Web BOM Integration Gate Dry-run

Codex Step 39A checks whether qualified web-derived Claims are eligible for
future BOM integration. It is a dry-run only.

Dry-run eligibility is not integration. Step 39A writes a report and audit
event, but it does not create a BOM Item, update `stores/bom/`, update Claim
BOM integration flags, create Conflict records, create Unknown Values, or create
Gap Reports.

Actual web-derived BOM integration is deferred to Step 39B.

## Eligibility Inputs

The gate reads qualified `claim_web_*` Claims that already passed the web Claim
qualification gate. A Claim can appear in a future BOM dry-run only when it:

- is a `Claim`
- is web-derived or records web conversion metadata
- has `status: qualified`
- has `qualification_status: qualified`
- records a qualification decision
- records `web_claim_qualification_gate: passed`
- has not performed BOM integration
- still requires a separate BOM integration decision
- has real supporting Evidence objects
- has supporting Evidence that traces to a qualified cached web Source
- does not use Evidence Candidate ids as support
- does not claim truth authority

## Dry-run Plan

For the controlled web fixture, the dry-run may propose a future item plan:

- proposed BOM Item id: `item_web_device_001_housing`
- proposed item name: `housing`
- proposed supporting Claim: `claim_web_device_001_housing_exists`
- proposed material Claim: `claim_web_device_001_housing_material_abs`
- proposed material name: `ABS`
- material grade: `unknown`
- material composition: `unknown`

This plan is a report-only proposal. It is not stored as a BOM Item.

After Step 39B, the gate remains useful as an eligibility and boundary check.
It allows only the controlled reviewed `item_web_device_001_housing` object when
the Step 39B decision/application metadata and Claim support are present. Other
web-derived BOM objects remain violations.

## Material Handling

Known material may be proposed only from a qualified material Claim with real
Evidence support. The dry-run does not infer material grade, composition, or
manufacturing process from a material name.

If future eligible material Claims conflict, Step 39A must report that Conflict
handling is needed instead of choosing one material. Step 39A does not create
Conflict, Unknown, or Gap objects.

## Process Boundary

Source-explicit process-related web Claims are excluded from BOM integration.
They may remain qualified normal Claims about source wording, but they are not
BOM integration eligible and cannot map into BOM process fields.

The dry-run must not create selected process, recommended process,
manufacturing feasibility, manufacturing route, process ranking, ProcessClaim,
ProcessEvidence, ManufacturingProcessEntity, or BOM process fields.

## Commands

Print a dry-run plan:

```bash
python -m scripts.web_bom_integration_gate dry-run --root .
```

Write the gate report:

```bash
python -m scripts.web_bom_integration_gate gate-check --root .
```

List eligible Claims:

```bash
python -m scripts.web_bom_integration_gate list-eligible-claims --root .
```

The report is written to:

- `views/web_bom_integration_gate_report.json`
- `views/web_bom_integration_gate_report.md`

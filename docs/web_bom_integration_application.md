# Web BOM Integration Application

Codex Step 39B applies a controlled reviewed BOM integration decision for the
local web fixture.

The application is intentionally narrow:

- only qualified web Claims that passed the Claim qualification gate can support
  the BOM Item
- a separate BOM integration decision is required
- the BOM Item is supported by Claims, not Evidence directly
- Evidence Candidate and Claim Candidate IDs cannot support the BOM Item
- generated BOM views remain generated summaries and are not source of truth

## Controlled Fixture Behavior

The controlled item is:

- `item_web_device_001_housing`

It is created from:

- item Claim: `claim_web_device_001_housing_exists`
- material Claim: `claim_web_device_001_housing_material_abs`

The material field group records:

- `material_status`: `material_known`
- `material_name`: `ABS`
- material Claim support
- material Evidence support
- material grade remains unknown
- material composition remains unknown

No material grade or composition is inferred from ABS.

## Process Boundary

The source-explicit process-related Claim remains a normal Claim:

- `claim_web_device_001_source_explicit_process_related`

It is explicitly excluded from BOM integration and cannot populate BOM process
fields. It does not create selected process, recommended process,
manufacturing feasibility, manufacturing route, process ranking, ProcessClaim,
ProcessEvidence, or ManufacturingProcessEntity objects.

## What Step 39B Does Not Do

Step 39B does not fetch URLs, perform web search, call AI providers, create a
production API, create a UI, create a database schema, create Conflict objects,
or create Unknown / Gap objects from web content.

It creates exactly one controlled web-derived BOM Item for the local fixture.
Broader web-derived BOM integration remains future work.

## Commands

```bash
python -m scripts.web_bom_integration_applier build-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001 --rationale "Qualified web item and material Claims passed the dry-run gate and are approved for controlled BOM integration."
python -m scripts.web_bom_integration_applier apply-decision --root . --decision-id web_bom_integration_decision_web_device_001_000001
python -m scripts.web_bom_integration_applier application-check --root .
```

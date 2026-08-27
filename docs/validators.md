# Validators

Validators are deterministic guardrails for the Evidence BOM MVP. They inspect
local object stores and generated output areas, then return validation reports.
They do not silently fix objects.

Validation failures produce rule reports with violation details and suggested
repairs. Critical validators block release.

Current core validators enforce:

- Claim objects must have supporting Evidence or inference justification.
- BOM Item objects must be supported by Claims.
- Evidence must not directly support a BOM Item.
- Confirmed BOM Items must have supported Claims or structured review
  references.
- Material is required-but-may-be-unknown for every BOM Item.
- Forbidden terms are enforced through the policy validator.

Step 5B adds the remaining first-wave guardrails:

- Unknown must not be blank. Unknown Value objects require explicit
  `unknown_reason` and `unknown_target`, and BOM Item unknown fields cannot be
  blank strings.
- Known material requires support. Material values in `material_field_group`
  must link to material Claim, Evidence, or Review support.
- `reliability_score` and related global score shortcuts are forbidden in
  stores and views.
- Conflicts must preserve all Conflicting Claims. Preferred Claim requires
  Resolution Rationale, and deleted Conflicting Claims are release-blocking.
- Audit events must remain valid and append-only-compatible.
- BOM table is generated view only. Views must not claim truth authority, and
  `stores/bom/` must not contain BOM Table source-of-truth objects.

The BOM table remains only a generated view. Validation preserves the Source ->
Evidence -> Claim -> BOM Item separation.

Run validation with:

```bash
python -m scripts.validation_runner --root .
```

# BOM Item Integration

BOM Item integration creates BOM Item objects from qualified or accepted Claim
objects. A BOM Item is not a Claim, and a BOM Item is not Evidence.

Every BOM Item must preserve its supporting Claims. Evidence must not directly
support a BOM Item; support still follows:

```text
Source -> Evidence -> Claim -> BOM Item
```

This step does not generate a BOM table, Evidence BOM view, final output, or
any file under `views/`. The BOM table remains a generated view only and is not
source of truth.

Material is initialized as Unknown in this step. The integrator writes an
explicit `material_unknown` structure and an unknown material field group, but
does not infer material from item name, appearance, process mentions, or Claim
text. Unknown Value and Gap Report objects are not generated here.

A confirmed BOM Item requires supporting Claims and either at least one
Evidence-supported Claim or a structured review reference. A Claim with only
inference justification is not enough for confirmed status without review.

Successful BOM Item creation and status changes create append-only Audit Events
and minimal Candidate Lifecycle records.

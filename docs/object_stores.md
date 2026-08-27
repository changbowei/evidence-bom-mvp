# Object Store Conventions

The Evidence BOM MVP uses local JSON files as minimal object store
conventions. This is an MVP file convention, not a production database schema.

Each object lives at:

```text
stores/<store_name>/<object_id>.json
```

Supported stores remain conceptually separate:

- `stores/source/`
- `stores/evidence/`
- `stores/claim/`
- `stores/bom/`
- `stores/conflict/`
- `stores/unknown_gap/`
- `stores/review/`
- `stores/lifecycle/`
- `stores/audit/`

Every object must include `object_type`, `object_id`, and `status`. The object
type must match the store, so Claim objects cannot be stored as BOM Items and
BOM Items cannot be stored as Claims.

The BOM table is still only a generated view under `views/`; it is not source
of truth. Future object conventions must preserve the Source -> Evidence ->
Claim -> BOM Item separation.

Audit-compatible fields may be added later, but this step does not implement
the Audit Event foundation.

# View Generation

Views are generated artifacts under `views/`. They are not source of truth and
must not be edited as truth.

Corrections target the underlying objects in the Source, Evidence, Claim, BOM,
Unknown / Gap, Conflict, Review, Lifecycle, and Audit stores.

The Evidence BOM view may look like a BOM table, but it is not canonical data.
It is generated from object stores and must preserve supporting Claims,
Unknowns, Conflicts, Gaps, material uncertainty, review state, lifecycle state,
and audit links.

The downstream handoff view preserves applicability and limitations. It must
not include selected manufacturing process or manufacturing feasibility.

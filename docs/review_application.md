# Review Application

Review decisions are structured object updates. A reviewer cannot directly edit
a BOM table or generated view to change truth state.

Applying a review decision changes underlying objects only. Each applied
decision requires a review target, decision, reason, Evidence considered, state
effect, and audit requirement.

Every applied decision creates an Audit Event. When the target object changes,
the target state change is also audited.

Unknown Values must remain explicit and cannot become blank. Gap Reports may be
reviewed or resolved as missingness records, but this step does not fill missing
values. Conflicting Claims must remain preserved; review cannot delete
non-preferred Claims.

BOM table views are not generated or edited in this step.

# Documentation

Design files under `docs/design/` are authoritative and must not be replaced by
implementation documentation.

This MVP preserves:

- Source -> Evidence -> Claim -> BOM Item separation.
- Object stores as the source of truth.
- BOM-like tables as generated views only.
- Material as required-but-may-be-unknown.
- Source-explicit process-related information as Claim data only.
- Append-only Audit Trail as conceptual history.

Implementation notes added here must not redefine architecture, ontology,
workflow, or terminology from the design files.

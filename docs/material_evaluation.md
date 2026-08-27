# Material Evaluation

Material is required-but-may-be-unknown for every BOM Item. Unknown material is
represented explicitly with an unknown target, reason, status, and affected
fields; blank material values are not valid material state.

Known material requires support from material Claims, Evidence derived from
those Claims, or a structured review reference. The evaluator does not silently
accept unsupported known material and does not convert unsupported material into
confirmed material.

Material grade cannot be inferred from a generic material name. A grade value
requires grade-specific Claim support or review support. Composition follows
the same rule.

Coating and surface finish remain separate from base material. A finish must
not be copied into material name or treated as base material.

Material state must not imply selected manufacturing process. Manufacturing
process reasoning belongs downstream in the Manufacturing Capability Analysis
Extension, not in BOM material fields.

Every material update creates an append-only Audit Event. This step does not
generate Unknown Value objects, Gap Report objects, generated views, API, UI, or
database schema.

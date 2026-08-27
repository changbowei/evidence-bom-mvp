# Unknown / Gap Generation

Unknown Value is explicit and typed. It records the unresolved target, affected
field or relation, reason, status, and related object links. Unknown Value is
not a blank field.

Gap Report describes missingness and impact. A Gap Report does not replace an
Unknown Value or Conflict; it points to missing coverage or downstream impact
that remains unresolved.

Material Unknown can create a downstream-relevant Gap Report. The generated
Unknown Value and Gap Report link back to the BOM Item and to each other, but
they do not infer material or resolve missingness.

Unknown Values and Gap Reports are audited on creation. This step does not
infer values, fill Unknowns, resolve Gaps, implement Human Review, create
generated views, or add API, UI, or database schema.

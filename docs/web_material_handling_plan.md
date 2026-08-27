# Web Material Handling Plan

Web-derived material handling follows the same MVP rules as existing local
fixtures.

Known material requires a supported qualified material Claim. The material Claim
must link to real Evidence, and the Evidence must trace back to qualified
Source content.

Missing material creates explicit Unknown / Gap records. Unknown / Gap are
explicit and must remain visible in reports and generated views.

Material conflicts must preserve conflicting Claims. Conflicting material Claims
create Conflict records, not silent resolution. A preferred Claim requires
structured resolution rationale and must not delete or hide non-preferred
Claims.

There is no material grade inference. Material grade and composition must not
be inferred from material name. Grade or composition values require explicit
Claim/Evidence support or structured review support.

The `material_field_group` remains required for every BOM Item. Web material
Claims must follow the same known-material rules as fixture 002 and the same
conflict-preservation rules as fixture 004.

material_field_group remains required for future web-derived BOM Items.

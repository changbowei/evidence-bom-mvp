# Policies

Policy files define controlled terms, forbidden shortcuts, and validation
expectations for the Evidence BOM MVP.

These policies must preserve the design guardrails:

- Do not collapse Source, Evidence, Claim, and BOM Item.
- Do not treat a generated BOM table as source of truth.
- Do not make material optional or blank when unknown.
- Do not add selected or recommended manufacturing process fields to BOM data.
- Do not treat Audit Trail as a debug log.

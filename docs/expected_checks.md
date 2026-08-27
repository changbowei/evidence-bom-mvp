# Expected Checks Runner

Expected checks are semi-automatic fixture checks. They do not require a
complete gold BOM and do not replace deterministic validators.

Expected checks verify required positives, required negatives,
evidence-grounded utility, material Unknown preservation, and protection of the
manufacturing process boundary. They are useful when the fixture is not mature
enough to compare against a complete canonical BOM.

Negative checks prevent selected process fields, manufacturing feasibility
fields, blank Unknowns, forbidden object keys, and generated views being treated
as truth.

The runner reads line-based checks from:

```text
fixtures/<fixture_id>/expected_checks.md
fixtures/<fixture_id>/expected_negative_checks.md
```

It writes only:

```text
views/expected_checks_report.json
views/expected_checks_report.md
stores/audit/<audit_id>.json
```

Expected checks do not create, repair, or modify Source, Evidence, Claim, BOM
Item, Unknown Value, Gap Report, Review, Lifecycle, or generated view content
beyond their own reports.

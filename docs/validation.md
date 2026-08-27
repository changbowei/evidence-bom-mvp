# Validation

Policy files define forbidden concepts and architecture shortcuts for the
Evidence BOM MVP. The first validator loads the forbidden terms from
`policies/forbidden_terms.md` and scans implementation output areas for those
patterns.

Design documents and policy files are allowed to mention forbidden terms because
they define the rules. Validators therefore exclude `docs/design/` and
`policies/` by default.

Stores and generated views must not contain forbidden terms as actual data
fields, implementation concepts, or source-of-truth concepts. The default scan
targets are:

- `stores/`
- `views/`
- `cli/`
- `scripts/`

The validation report includes the rule name, pass/fail status, violation
count, and each violation path, line number, matched term, severity, and release
blocking status.

Run the standard-library tests with:

```bash
python -m unittest discover -s tests
```

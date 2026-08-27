# MVP Release Check

The MVP release check verifies that the repository is ready for an `mvp-v0.1`
release-style tag. It does not create or repair knowledge objects.

The checker verifies:

- required documentation exists
- required generated reports exist and passed
- policy validation passes
- deterministic validation passes
- Audit Replay passes
- fixture suite and multi-fixture suite pass
- `test_device_001` MVP closure passes
- all five current fixtures remain represented
- each fixture readiness remains `ready_with_limitations`
- generated views do not claim source-of-truth authority
- real AI provider integration is not enabled

Readiness remains `ready_with_limitations` because the fixtures are partial
regression packets, not complete gold BOMs. Explicit Unknown Values, material
Gaps, material Conflict, and bad Source exclusion are expected fixture outcomes.

Generated views are summaries of object stores only. Corrections must target
underlying Source, Evidence, Claim, BOM Item, Unknown / Gap, Conflict, Review,
Lifecycle, or Audit objects through supported workflows.

Run the release check with:

```bash
python -m scripts.mvp_release_check --root .
```

The checker writes:

```text
views/mvp_release_report.json
views/mvp_release_report.md
```

and appends one Audit Event.

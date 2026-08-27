# Test Runtime and Audit Hygiene

Step 37.1 adds local check profiles for the growing MVP workflow. The goal is
to make daily development checks clear without weakening the release checks.
Step 42 keeps that model and adds an acceptance profile plus an inspection-only
runtime profiler for the stable web-assisted v0.2 baseline.

## Why Runtime Grew

The MVP now includes deterministic fixture runners, multi-fixture closure,
release checks, web candidate intake, cache provenance, Source qualification,
candidate extraction, Claim candidate generation, structured review planning,
review application, and a controlled web conversion fixture.

Many of those commands refresh generated reports. Several also append Audit
Events because report generation and semantic fixture runs are auditable
workflow actions. Full `unittest` runs are therefore slower when tests exercise
nested end-to-end checks repeatedly.

## Check Profiles

Use the fast profile for routine local edits:

```bash
python -m scripts.check_profiles fast --root .
```

Fast checks run policy validation, deterministic validation, report
availability, and the web runtime boundary scan. They intentionally skip full
Audit Replay and suite orchestration.

Use the web profile when changing web-assisted candidate workflow code:

```bash
python -m scripts.check_profiles web --root .
```

Web checks run the current web planning, intake, registration, cache,
qualification, candidate, review, application, Claim/BOM planning, web Claim
qualification gate, and web BOM integration dry-run gate checks.
After Step 39B they also run the controlled web BOM integration application
check.

Use the acceptance profile after targeted tests for normal step acceptance:

```bash
python -m scripts.check_profiles acceptance --root .
```

Acceptance runs policy validation, deterministic validation, the web profile,
manual web E2E closure, and the web v0.2 release check without running full
test discovery.

Use the release profile for release-style closure:

```bash
python -m scripts.check_profiles release --root .
```

Release checks remain authoritative. They run policy, validation, Audit Replay,
fixture suite, multi-fixture suite, MVP toolkit checks, MVP release check, web
pipeline checks, the web Claim qualification gate, the web BOM integration
dry-run gate, the controlled web BOM integration application check, and the
controlled web conversion fixture.

## Profile Report

Generate a profile guidance report with:

```bash
python -m scripts.check_profiles profile-report --root .
```

This writes:

- `views/check_profile_report.json`
- `views/check_profile_report.md`

The report is a generated view and is not source of truth.

## Runtime Summary

Use runtime-summary or the runtime profiler to inspect audit growth and likely
slow test patterns:

```bash
python -m scripts.check_profiles runtime-summary --root .
python -m scripts.test_runtime_profiler profile --root .
```

The profiler writes `views/test_runtime_profile_report.json` and
`views/test_runtime_profile_report.md`. It does not run full `unittest`
discovery, delete audit events, rewrite audit history, or mutate knowledge
stores.

## Audit Hygiene

Audit Events are append-only. This step does not delete, rewrite, compact, or
remove existing audit history.

Some profile commands delegate to existing checkers that already append Audit
Events when they refresh reports. That behavior is intentional and keeps report
generation auditable. The fast profile avoids the heavier replay and suite
orchestration path for routine work.

## Guardrails

Check profiles do not create Source, Evidence, Claim, or BOM objects directly.
They do not change object schemas, weaken validators, enable live web fetch,
enable AI providers, or add BOM shortcuts. The release profile remains the
authoritative gate when a step needs full local closure. Full discovery should
be run once for release tagging or broad shared-module changes, but it should
not be run repeatedly during ordinary development.

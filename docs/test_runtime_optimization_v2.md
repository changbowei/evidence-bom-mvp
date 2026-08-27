# Test Runtime Optimization v2

Step 42 adds a second runtime hygiene layer after the controlled
web-assisted v0.2 baseline. The project now has enough end-to-end checks,
release checks, generated reports, and append-only audit events that full
`unittest` discovery is expected to be slow for daily work.

This step does not weaken validators or release checks. It separates daily
developer checks from step acceptance and release checks so slow paths remain
available without being run repeatedly during every edit.

## Daily Development Workflow

Use the fast profile and the targeted test for the file or feature being
changed:

```bash
python -m scripts.check_profiles fast --root .
python -m unittest tests/test_<target>.py -v
```

The fast profile runs policy validation, deterministic validation, report
availability checks, and the web runtime boundary scan. It does not run full
test discovery or the release profile.

## Web Pipeline Workflow

Use the web profile for web-assisted candidate, review, qualification, and
controlled BOM integration work:

```bash
python -m scripts.check_profiles web --root .
```

The web profile runs the current web pipeline checks. It does not run full
test discovery and does not call the release profile internally.

## Step Acceptance Workflow

After targeted tests pass, use the acceptance profile:

```bash
python -m scripts.check_profiles acceptance --root .
```

The acceptance profile runs policy validation, deterministic validation, the
web profile, manual web E2E closure, and the web v0.2 release checker through
direct check modules. It still does not run full `unittest` discovery.

Full discovery is still required before release tagging, after broad
shared-module changes, or when a step changes validation behavior.

## Release Workflow

Use the release profile for authoritative local closure:

```bash
python -m scripts.check_profiles release --root .
python -m unittest discover -s tests
```

The release profile remains the heavier profile. It may run Audit Replay, MVP
release checks, web release checks, fixture suites, and toolkit checks.

## Runtime Summary

Use runtime-summary or the profiler when you need visibility into audit growth
and likely slow test patterns:

```bash
python -m scripts.check_profiles runtime-summary --root .
python -m scripts.test_runtime_profiler profile --root .
```

The profiler writes:

- `views/test_runtime_profile_report.json`
- `views/test_runtime_profile_report.md`

The profiler inspects test files, audit event counts, and report inventory. It
does not run full discovery, delete audit events, compact audit history, or
modify Source, Evidence, Claim, BOM, Review, or Lifecycle stores.

## Audit And Reports

Audit remains append-only. Generated reports may refresh when explicit checks
run, and report generation may append audit events where existing checkers
already do so. Runtime profiling reports audit growth; it does not rewrite it.

## Guardrails

Check profiles and runtime profiling do not change Evidence BOM semantics,
object schemas, validator rules, generated view authority, web fetch behavior,
AI provider behavior, or BOM integration rules.

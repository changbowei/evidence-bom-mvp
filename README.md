# Evidence BOM MVP

This repository implements a local-first Evidence BOM MVP. It is not an official complete BOM generator and does not claim a final canonical BOM.

The authoritative implementation context is:

- `AGENTS.md`
- `docs/design/CODING_GUARDRAILS.md`
- `docs/design/I3_BUILD_PLAN.md`

## Core Model

The MVP preserves this mandatory separation:

```text
Source -> Evidence -> Claim -> BOM Item
```

Generated BOM-like views under `views/` are summaries only. The source of truth
is the object-based knowledge structure under `stores/`.

Material is required for every BOM Item, but it may be explicitly Unknown.
Known material must be supported by Claim / Evidence or structured Human Review.

Manufacturing process selection is outside the BOM scope. Source-explicit
process wording may be preserved only as a Claim.

AI candidate generation is mock-only and candidate-only. It does not call real
AI providers and does not directly create confirmed Evidence, Claims, BOM
Items, or final BOM output.

## Run Tests

```bash
python -m unittest discover -s tests
```

## Run Core Checks

```bash
python -m scripts.mvp_toolkit run-checks --root .
```

Useful individual checks:

```bash
python -m scripts.policy_validator --root .
python -m scripts.validation_runner --root .
python -m scripts.audit_replay replay-audit --root .
python -m scripts.fixture_suite_runner run-fixture-suite --root .
python -m scripts.multi_fixture_e2e_suite --root .
```

## View Status And Reports

```bash
python -m scripts.mvp_toolkit status --root .
python -m scripts.mvp_toolkit list-fixtures --root .
python -m scripts.mvp_toolkit report-index --root .
```

Generated reports and conceptual views are under `views/`. Corrections must
target underlying objects and audited workflows, not generated view rows.

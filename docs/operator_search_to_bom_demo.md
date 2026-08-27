# Operator Search-to-Evidence-BOM Demo Closure

Codex Step 57 closes the complete operator-guided mock-search workflow in a
temporary isolated workspace. It performs no live search, live URL fetch,
browser automation, provider call, or network access. Search metadata comes
from `fixtures/web_search_mock_001/search_results.json`; page content comes
from the operator-controlled local `saved_webpage.txt` fixture.

## Workflow

The runner invokes each existing stage separately:

```text
Mock Search Result
-> Web Source Candidate
-> registered Source
-> local cache/provenance
-> qualified Source
-> Evidence Candidate
-> Claim Candidate
-> pending Review Packet
-> Review Decision
-> formal Evidence and unqualified Claim conversion
-> Claim qualification
-> controlled BOM integration
-> generated Evidence BOM view
```

Before every mutating stage, the runner calls the same operation without its
confirmation flag and verifies both a structured `blocked` result and zero
workspace mutation. It then invokes the confirmed operation explicitly. No
stage silently starts the next stage.

## Boundaries

Search results, snippets, and URLs are not Evidence. A Web Source Candidate is
not a Source. Cached Source content is not Evidence. Evidence Candidates and
Claim Candidates remain candidates until reviewed conversion. Converted
Claims remain unqualified until a separate qualification decision and
application. Qualified Claims are not integrated until a separate BOM
decision and application.

The resulting BOM Item is supported by qualified Claims. Its known `ABS`
material preserves the qualified material Claim and formal Evidence chain;
unsupported grade and composition remain unknown. Source-explicit process
wording remains a normal Claim with the process boundary and is excluded from
BOM integration.

The generated Evidence BOM view is derived output, never a truth store. All
Sources, cache artifacts, candidates, reviews, Evidence, Claims, audit events,
and BOM objects produced by the demo remain inside the temporary workspace and
are discarded. Only the closure report and one report audit event are written
to the repository root.

## Run

```bash
python -m scripts.run_operator_search_to_bom_demo --root .
```

Inspect:

```text
views/operator_search_to_bom_demo_report.json
views/operator_search_to_bom_demo_report.md
```

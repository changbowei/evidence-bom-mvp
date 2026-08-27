# Web-assisted Evidence BOM v0.2 Plan

## Objective

The v0.2 objective is to plan a web-assisted research path that can identify
candidate Sources while preserving the existing Evidence BOM architecture.
This is planning only. It does not enable web search, web fetching, real AI
provider calls, or web-derived knowledge objects.

Web-assisted does not mean web-to-BOM. Web search results are not Evidence, web
pages are not automatically Evidence, and web summaries must not become Claims
or BOM Items without the existing Source -> Evidence -> Claim -> BOM Item flow.

## v0.1 Baseline

The v0.1 baseline remains local-first, file-based, deterministic, audited, and
validation-gated. Generated views are not source of truth. Current fixture
readiness is expected to remain `ready_with_limitations` because fixtures are
partial regression packets, not complete gold BOMs.

## Target Workflow

```text
Web Search Query
-> Search Result Candidate
-> Web Source Candidate
-> Source Registration
-> Source Qualification
-> Cached Web Artifact
-> Extracted Web Text
-> Evidence Candidate
-> Claim Candidate
-> Structured Review
-> Validated Claim
-> BOM Item integration
-> Generated Evidence BOM view
```

Every step after web discovery must preserve provenance, qualification,
validation, structured review where needed, and append-only Audit Events.

## Out Of Scope

- real web search
- webpage fetching or caching implementation
- Source objects created from web content
- Evidence, Claim, BOM Item, Conflict, Unknown, Gap, Review, or Lifecycle
  objects created from web content
- API, UI, database schema, or one-shot prompt-to-BOM
- manufacturing process selection or feasibility assessment
- real AI provider integration

Expected readiness for planned v0.2 work remains `ready_with_limitations` until
new fixtures prove the web-assisted flow without hidden shortcuts.

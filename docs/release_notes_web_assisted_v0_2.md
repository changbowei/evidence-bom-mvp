# Release Notes: Web-assisted v0.2

`web-assisted-v0.2` builds on the v0.1.1 local Evidence BOM baseline with a
controlled manual web-assisted path. It is still not a production BOM system,
not a real web search tool, and not an official complete BOM generator.

## Baseline

The v0.1.1 baseline remains intact:

- local file-based object stores
- Source -> Evidence -> Claim -> BOM Item separation
- generated views that are not source of truth
- deterministic validators
- append-only Audit Trail
- fixture suites, readiness reports, expected checks, and MVP release checks
- mock-only, candidate-only AI preparation

## Web-assisted Additions

v0.2 includes:

- web-assisted planning pack
- Web Source Candidate intake
- Web Source registration from manual URL metadata
- manual cache/provenance capture from a local saved file
- Web Source qualification for Evidence Candidate extraction
- deterministic Evidence Candidate extraction from cached local content
- deterministic Claim Candidate generation
- structured web candidate review planning
- structured review decision application
- conversion of accepted candidates into traceable Evidence and Claim objects
- web Claim qualification gate
- web BOM integration dry-run gate
- controlled web BOM integration for `item_web_device_001_housing`
- manual web E2E closure check
- v0.2 release check

## Controlled Fixture

The controlled fixture proves that local saved web content can move through:

```text
Web Source Candidate
-> registered Web Source
-> cached provenance artifact
-> Source qualification
-> Evidence Candidate
-> Claim Candidate
-> Review Packet
-> Review Decision / Application
-> converted Evidence / Claim
-> qualified Claim
-> BOM integration decision / application
-> web-derived BOM Item
-> generated Evidence BOM view
```

The controlled BOM Item is supported by qualified item and material Claims. The
material value `ABS` is applied from qualified material Claim support. Material
grade and composition remain unknown.

## Boundaries

v0.2 does not enable real web search, real URL fetching, external AI provider
calls, production API, production UI, database schema, or one-shot
prompt-to-BOM behavior.

Web Source Candidates are not Sources until registered. Evidence Candidates
are not Evidence. Claim Candidates are not Claims. BOM Items must be supported
by Claims, not Evidence directly.

Source-explicit process wording remains a normal Claim. It is excluded from
BOM process fields and does not create process selection, process
recommendation, manufacturing feasibility, process entities, or manufacturing
route data.

## Limitations

- the web path uses a controlled local fixture only
- the saved page is manually supplied and not fetched
- no real web search or provider integration exists
- only one controlled web-derived BOM Item exists
- no complete gold BOM exists
- generated views remain summaries, not source of truth
- readiness remains limited by fixture scope

## Next Recommended Steps

Tag `web-assisted-v0.2`, or plan Codex Step 42 for a disabled-by-default web
fetch adapter design.

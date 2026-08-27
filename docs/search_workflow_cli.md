# Search Workflow CLI Demo

Codex Step 50 provides an operator-facing walkthrough for the existing local
mock-search workflow. It does not enable live search, network access, URL
fetching, provider clients, or API keys.

## Inspect Status

```bash
python -m scripts.search_workflow_cli status --root .
```

Status is read-only. It summarizes disabled live search and fetch state, local
fixture availability, candidate packet availability, candidate count, release
report status, and downstream object exclusion. It does not write or mutate
stores.

## Run The Local Demo

Validate the fixture and existing candidate packet:

```bash
python -m scripts.search_workflow_cli demo --root . \
  --input-file fixtures/web_search_mock_001/search_results.json \
  --packet-id web_source_candidate_packet_mock_search_001
```

The demo writes generated reports under `views/` and may append one Audit
Event. It does not execute any downstream command.

To explicitly create a new candidate-only packet from the local fixture:

```bash
python -m scripts.search_workflow_cli demo --root . \
  --input-file fixtures/web_search_mock_001/search_results.json \
  --packet-id web_source_candidate_packet_mock_search_cli_001 \
  --create-packet
```

This delegates to the existing mock search result adapter. The only permitted
knowledge-workflow output is a Candidate Lifecycle packet under
`stores/lifecycle/`. It does not create a Source, Evidence, Claim, BOM Item,
Conflict, Unknown Value, Gap Report, or Review object.

## Manual Continuation

```bash
python -m scripts.search_workflow_cli next-commands --root . \
  --packet-id web_source_candidate_packet_mock_search_001
```

The returned commands are informational and have `executed: false`. An
operator may separately validate candidates, register a Source, capture a
local cache artifact, and qualify the Source. None of those stages are run by
the walkthrough.

Search results, snippets, and URLs are not Evidence. Source registration does
not make cached content Evidence. Evidence Candidate extraction and every
later review, conversion, qualification, and BOM integration stage remain
explicit and separate.

## Report Meaning

`views/search_workflow_demo_report.json` and `.md` are generated summaries,
not source of truth. A passing report requires disabled live/network/fetch
state, a valid candidate-only packet, and zero mock-search Source, Evidence,
Claim, or BOM objects.

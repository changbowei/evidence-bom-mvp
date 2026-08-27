# Web Source Candidate Intake

Step 28 adds local manual intake for Web Source Candidate packets.

A Web Source Candidate is a proposed web-origin source reference. It is not a
Source, not Evidence, not a Claim, and not a BOM Item. Candidate intake records
metadata supplied by an operator so later steps can decide whether the candidate
should be registered, cached, qualified, extracted, reviewed, and converted
through the existing object pipeline.

## What Intake Does

The intake command writes candidate-only packets under `stores/lifecycle/`.
Packets use `object_type: Candidate Lifecycle` and
`candidate_type: web_source_candidate`.

Each candidate records:

- search query
- result title
- result URL
- result snippet
- discovery method
- proposed source type
- target device context
- applicability and authority hints
- risk flags
- qualification, cache, and audit requirements

The command never fetches the URL, opens a browser, inspects page content, or
creates Source, Evidence, Claim, BOM, Conflict, Unknown, Gap, or Review objects.

## Why URL And Snippet Are Not Evidence

A URL only identifies a possible place to look. A search result snippet is
search metadata, not controlled source content. Neither one may support a Claim
or BOM Item.

Before web-origin material can affect knowledge state, a later step must:

1. register or import the candidate through a controlled Source path
2. capture a cache artifact with provenance
3. qualify the Source
4. create extracted text artifacts
5. create candidate Evidence and candidate Claims
6. validate and review candidates before conversion
7. audit every semantic state change

## Commands

Create a candidate packet:

```bash
python -m scripts.web_source_candidate_intake create-candidate \
  --root . \
  --packet-id web_source_candidate_packet_manual_001 \
  --search-query "example device manual material" \
  --result-title "Example Device Manual" \
  --result-url "https://example.com/device-manual" \
  --result-snippet "Example search result snippet" \
  --target-device-context "example device" \
  --proposed-source-type "webpage"
```

List recorded packets:

```bash
python -m scripts.web_source_candidate_intake list-candidates --root .
```

Validate recorded packets:

```bash
python -m scripts.web_source_candidate_intake validate-candidates --root .
```

Write an intake report:

```bash
python -m scripts.web_source_candidate_intake intake-check --root .
```

The intake report is written to:

- `views/web_source_candidate_intake_report.json`
- `views/web_source_candidate_intake_report.md`

## Deferred Work

Manual URL import and local cache capture are implemented in later steps. Web
Source qualification, web text extraction, candidate conversion, and
web-assisted fixture execution remain deferred to later v0.2 steps.

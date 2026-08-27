# Web Source Qualification Report

generated_view: true
source_of_truth: false
generated_from: stores/source
do_not_edit_as_truth: true

- status: passed
- passed: true
- web_source_count: 1
- qualified_source_count: 1
- excluded_source_count: 0
- evidence_candidate_eligible_count: 1
- invalid_source_count: 0
- blocking_issue_count: 0
- next_recommended_step: Codex Step 32 - Web Evidence Candidate Extraction

## Web Sources
- source_web_device_001_manual: qualification=qualified_for_evidence_candidate_extraction, cache=cached, provenance=captured, candidate_eligible=true

## Blocking Issues
- None.

## Limitations
- Qualified cached web Sources are eligible only for future Evidence candidate extraction.
- Qualification does not create Evidence, Claims, BOM Items, or extracted artifacts.
- Cached content remains Source content until later extraction and conversion steps.

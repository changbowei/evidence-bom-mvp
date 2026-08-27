# Web Cache Provenance Report

generated_view: true
source_of_truth: false
generated_from: sources/web_cache and stores/source
do_not_edit_as_truth: true

- status: passed
- passed: true
- cache_artifact_count: 1
- cached_source_count: 1
- evidence_eligible_count: 1
- invalid_cache_count: 0
- blocking_issue_count: 0
- next_recommended_step: Codex Step 31 - Web Source Qualification Workflow

## Cached Sources
- source_web_device_001_manual: cache=cached, provenance=captured, artifact=web_cache_artifact_source_web_device_001_manual_000001, evidence_eligible=true

## Cache Artifacts
- web_cache_artifact_source_web_device_001_manual_000001: source=source_web_device_001_manual, cache=cached, provenance=captured, evidence_status=not_evidence, extraction=not_extracted

## Blocking Issues
- None.

## Limitations
- Cached web content is captured Source content, not Evidence.
- Step 30 does not extract text, create Evidence, create Claims, or integrate BOM Items.
- Web Sources remain not evidence eligible until a later qualification step explicitly allows it.

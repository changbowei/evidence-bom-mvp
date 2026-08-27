# Test Runtime Profile Report

generated_view: true
source_of_truth: false
generated_from: test runtime profiler
do_not_edit_as_truth: true

- status: warning
- passed: true
- audit_event_count: 1162
- report_count: 64
- expensive_pattern_warning_count: 66
- next_recommended_step: Codex Step 43 - Disabled-by-default Web Fetch Adapter Planning

## Recommended Daily Commands
- `python -m scripts.check_profiles fast --root .`
- `python -m unittest tests/test_<target>.py -v`
- `python -m scripts.check_profiles runtime-summary --root .`

## Recommended Step Acceptance Commands
- `python -m scripts.check_profiles fast --root .`
- `python -m scripts.check_profiles web --root .`
- `python -m scripts.check_profiles acceptance --root .`
- `python -m unittest tests/test_<step>.py -v`

## Recommended Release Commands
- `python -m scripts.check_profiles release --root .`
- `python -m scripts.web_v0_2_release_check --root .`
- `python -m unittest discover -s tests`

## Warnings
- tests/test_audit_replay.py: Audit Replay function call inside tests
- tests/test_check_profiles.py: release profile CLI reference inside tests
- tests/test_check_profiles.py: release profile function call inside tests
- tests/test_mvp_release_check.py: MVP toolkit full-check function call inside tests
- tests/test_mvp_release_check.py: Audit Replay function call inside tests
- tests/test_mvp_release_check.py: MVP release check function call inside tests
- tests/test_mvp_toolkit.py: MVP toolkit full-check function call inside tests
- tests/test_mvp_toolkit.py: Audit Replay function call inside tests
- tests/test_run_web_device_001_candidate_conversion.py: MVP toolkit full-check function call inside tests
- tests/test_run_web_device_001_candidate_conversion.py: Audit Replay function call inside tests
- tests/test_run_web_device_001_candidate_conversion.py: MVP release check function call inside tests
- tests/test_test_runtime_profiler.py: full test discovery reference inside tests
- tests/test_test_runtime_profiler.py: release profile CLI reference inside tests
- tests/test_test_runtime_profiler.py: release profile function call inside tests
- tests/test_test_runtime_profiler.py: Audit Replay function call inside tests
- tests/test_test_runtime_profiler.py: MVP release check function call inside tests
- tests/test_test_runtime_profiler.py: web v0.2 release check function call inside tests
- tests/test_view_generator_material_rendering.py: MVP toolkit full-check function call inside tests
- tests/test_view_generator_material_rendering.py: Audit Replay function call inside tests
- tests/test_view_generator_material_rendering.py: MVP release check function call inside tests
- tests/test_web_bom_integration_applier.py: MVP toolkit full-check function call inside tests
- tests/test_web_bom_integration_applier.py: Audit Replay function call inside tests
- tests/test_web_bom_integration_applier.py: MVP release check function call inside tests
- tests/test_web_bom_integration_gate.py: MVP toolkit full-check function call inside tests
- tests/test_web_bom_integration_gate.py: Audit Replay function call inside tests
- tests/test_web_bom_integration_gate.py: MVP release check function call inside tests
- tests/test_web_cache_provenance.py: MVP toolkit full-check function call inside tests
- tests/test_web_cache_provenance.py: Audit Replay function call inside tests
- tests/test_web_cache_provenance.py: MVP release check function call inside tests
- tests/test_web_candidate_review_applier.py: MVP toolkit full-check function call inside tests
- tests/test_web_candidate_review_applier.py: Audit Replay function call inside tests
- tests/test_web_candidate_review_applier.py: MVP release check function call inside tests
- tests/test_web_candidate_review_planner.py: MVP toolkit full-check function call inside tests
- tests/test_web_candidate_review_planner.py: Audit Replay function call inside tests
- tests/test_web_candidate_review_planner.py: MVP release check function call inside tests
- tests/test_web_claim_bom_planning_check.py: MVP toolkit full-check function call inside tests
- tests/test_web_claim_bom_planning_check.py: Audit Replay function call inside tests
- tests/test_web_claim_bom_planning_check.py: MVP release check function call inside tests
- tests/test_web_claim_candidate_generator.py: MVP toolkit full-check function call inside tests
- tests/test_web_claim_candidate_generator.py: Audit Replay function call inside tests
- tests/test_web_claim_candidate_generator.py: MVP release check function call inside tests
- tests/test_web_claim_qualification_gate.py: MVP toolkit full-check function call inside tests
- tests/test_web_claim_qualification_gate.py: Audit Replay function call inside tests
- tests/test_web_claim_qualification_gate.py: MVP release check function call inside tests
- tests/test_web_evidence_candidate_extractor.py: MVP toolkit full-check function call inside tests
- tests/test_web_evidence_candidate_extractor.py: Audit Replay function call inside tests
- tests/test_web_evidence_candidate_extractor.py: MVP release check function call inside tests
- tests/test_web_manual_e2e_closure.py: Audit Replay function call inside tests
- tests/test_web_manual_e2e_closure.py: MVP release check function call inside tests
- tests/test_web_source_candidate_intake.py: MVP toolkit full-check function call inside tests
- tests/test_web_source_candidate_intake.py: Audit Replay function call inside tests
- tests/test_web_source_candidate_intake.py: MVP release check function call inside tests
- tests/test_web_source_qualification.py: MVP toolkit full-check function call inside tests
- tests/test_web_source_qualification.py: Audit Replay function call inside tests
- tests/test_web_source_qualification.py: MVP release check function call inside tests
- tests/test_web_source_registry_adapter.py: MVP toolkit full-check function call inside tests
- tests/test_web_source_registry_adapter.py: Audit Replay function call inside tests
- tests/test_web_source_registry_adapter.py: MVP release check function call inside tests
- tests/test_web_v0_2_planning_check.py: MVP toolkit full-check function call inside tests
- tests/test_web_v0_2_planning_check.py: Audit Replay function call inside tests
- tests/test_web_v0_2_planning_check.py: MVP release check function call inside tests
- tests/test_web_v0_2_release_check.py: release profile function call inside tests
- tests/test_web_v0_2_release_check.py: MVP toolkit full-check function call inside tests
- tests/test_web_v0_2_release_check.py: Audit Replay function call inside tests
- tests/test_web_v0_2_release_check.py: MVP release check function call inside tests
- tests/test_web_v0_2_release_check.py: web v0.2 release check function call inside tests

## Limitations
- Runtime profiling is inspection-only and does not execute full test discovery.
- Audit inventory is reported without deleting, compacting, or rewriting events.
- Generated reports may refresh through explicit profile or release commands.

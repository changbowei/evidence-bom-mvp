# Check Profile Report

generated_view: true
source_of_truth: false
generated_from: check profile guidance and fast checks
do_not_edit_as_truth: true

- status: passed
- passed: true
- recommended_daily_profile: fast
- recommended_step_acceptance_profile: acceptance
- recommended_release_profile: release
- blocking_issue_count: 0
- next_recommended_step: Codex Step 43 - Disabled-by-default Web Fetch Adapter Planning

## Profiles
- fast: passed (runtime: short)
- web: available (runtime: medium)
- acceptance: available (runtime: medium)
- release: available (runtime: long)
- runtime-summary: available (runtime: short)

## Blocking Issues
- None.

## Limitations
- Check profiles organize local validation but do not replace release checks.
- Fast checks intentionally skip full replay and suite orchestration.
- Audit events remain append-only and are never compacted by this module.

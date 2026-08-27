"""Planning-only checks for a disabled-by-default future live search adapter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event


PLANNING_STAGE = "disabled_by_default_live_search_adapter"
REPORT_JSON = "live_search_adapter_planning_report.json"
REPORT_MD = "live_search_adapter_planning_report.md"
MOCK_SEARCH_RELEASE_REPORT = "web_search_mock_release_report.json"
WEB_V02_RELEASE_REPORT = "web_v0_2_release_report.json"
REQUIRED_LIVE_SEARCH_DOCS = (
    "docs/live_search_adapter_plan.md",
    "docs/live_search_disabled_by_default_policy.md",
    "docs/live_search_provider_boundary.md",
    "docs/live_search_result_provenance.md",
    "docs/live_search_to_candidate_workflow.md",
)
RUNTIME_MARKERS = (
    ("requests" + ".get", "network runtime marker"),
    ("urllib" + ".request" + ".urlopen", "network runtime marker"),
    ("ht" + "tpx", "network library marker"),
    ("aio" + "http", "network library marker"),
    ("selen" + "ium", "browser runtime marker"),
    ("play" + "wright", "browser runtime marker"),
    ("subprocess" + ".run" + "([\"cu" + "rl\"", "network command marker"),
    ("subprocess" + ".run" + "([\"w" + "get\"", "network command marker"),
    ("cu" + "rl " + "http", "network command marker"),
    ("w" + "get " + "http", "network command marker"),
    ("search" + " engine" + " api", "search provider runtime marker"),
    ("OPEN" + "AI" + "_API" + "_KEY", "provider credential marker"),
    ("ANTHROPIC" + "_API" + "_KEY", "provider credential marker"),
    ("GEMINI" + "_API" + "_KEY", "provider credential marker"),
    ("BING" + "_API" + "_KEY", "search credential marker"),
    ("GOOGLE" + "_API" + "_KEY", "search credential marker"),
    ("SERP" + "API" + "_API" + "_KEY", "search credential marker"),
)
CLI_MARKERS = (
    ("live" + "-search", "live search command marker"),
    ("--" + "live", "live search flag marker"),
    ("--" + "enable" + "-network", "network enable flag marker"),
    ("--" + "search" + "-api" + "-key", "search credential flag marker"),
)
BOUNDARY_TERMS = (
    "selected" + "_process",
    "recommended" + "_process",
    "manufacturing" + "_feasibility",
    "process" + "_selection",
    "process" + "_recommendation",
    "reliability" + "_score",
    "Process" + "Claim",
    "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity",
    "Process" + " Inference" + " Agent",
)
TRUTH_KEY = "source" + "_of" + "_truth"


class LiveSearchAdapterPlanningCheckError(ValueError):
    """Raised when the live search planning report cannot be written."""


def run_live_search_adapter_planning_check(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Run disabled-by-default live search planning checks and write a report."""
    root_path = Path(root)
    documentation = check_required_live_search_docs(root_path)
    disabled = check_disabled_by_default_language(root_path)
    candidate_only = check_candidate_only_language(root_path)
    provenance = check_provenance_language(root_path)
    runtime = check_no_live_search_runtime_enabled(root_path)
    credentials = check_no_search_api_key_requirements(root_path)
    mock_baseline = check_existing_mock_search_baseline(root_path, include_baseline=include_baseline)
    web_baseline = check_existing_web_v0_2_baseline(root_path, include_baseline=include_baseline)

    groups = (documentation, disabled, candidate_only, provenance, runtime, credentials, mock_baseline, web_baseline)
    blocking_issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    for group in groups:
        blocking_issues.extend(dict(issue) for issue in group.get("blocking_issues", []))
        warnings.extend(dict(warning) for warning in group.get("warnings", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "planning_stage": PLANNING_STAGE,
        "documentation_checks": documentation["checks"],
        "boundary_checks": disabled["checks"] + candidate_only["checks"] + provenance["checks"],
        "runtime_checks": runtime["checks"] + credentials["checks"],
        "baseline_checks": mock_baseline["checks"] + web_baseline["checks"],
        "warnings": warnings,
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 48 is planning only and does not implement live search.",
            "Future live search must remain disabled by default until a separately gated implementation step.",
            "Search results, snippets, URLs, and rank remain untrusted candidate metadata only.",
        ],
        "next_recommended_step": "Codex Step 49 - Disabled Live Search Adapter Skeleton or Search Workflow CLI Demo",
    }
    return write_live_search_adapter_planning_report(root_path, report)


def check_required_live_search_docs(root: Path | str) -> dict[str, Any]:
    """Verify the required live search planning documents exist."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for relative_path in REQUIRED_LIVE_SEARCH_DOCS:
        _add_check(
            checks,
            issues,
            f"document:{relative_path}",
            (root_path / relative_path).is_file(),
            relative_path,
            "required live search planning document is missing",
        )
    return _group("documentation_checks", checks, issues)


def check_disabled_by_default_language(root: Path | str) -> dict[str, Any]:
    """Verify planning docs state live search remains disabled and explicit."""
    combined = _combined_live_search_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("live_search_disabled_by_default", ("disabled by default",)),
        ("explicit_operator_command", ("explicit operator command",)),
        ("explicit_configuration", ("explicit configuration",)),
        ("no_background_search", ("no background search",)),
        ("no_release_check_live_search", ("release checks must not run live search",)),
        ("no_live_internet_tests", ("no tests require live internet",)),
        ("dry_run_or_mock_mode", ("dry-run", "mock mode")),
    )
    _require_phrases(combined, checks, issues, required, "docs/live_search_*.md")

    disallowed = (
        ("background_search_allowed", "background search may run automatically"),
        ("release_check_runs_live_search", "release checks run live search automatically"),
        ("live_internet_tests_required", "tests must require live internet"),
        ("env_silently_enables_search", "environment variable may silently enable search"),
    )
    for name, phrase in disallowed:
        _add_check(checks, issues, name, phrase not in combined, "docs/live_search_*.md", "live search planning document implies an unsafe enablement path")
    return _group("disabled_by_default_checks", checks, issues)


def check_candidate_only_language(root: Path | str) -> dict[str, Any]:
    """Verify docs preserve candidate-only search result boundaries."""
    combined = _combined_live_search_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("search_output_candidate_only", ("candidate-only",)),
        ("search_result_candidate_payload", ("search result candidate",)),
        ("web_source_candidate_packet", ("web source candidate",)),
        ("search_results_not_evidence", ("search results are not evidence",)),
        ("snippets_not_evidence", ("snippets are not evidence",)),
        ("urls_not_evidence", ("urls are not evidence",)),
        ("rank_not_authority", ("rank is not authority",)),
        ("no_direct_source_creation", ("no direct source creation",)),
        ("no_direct_evidence_creation", ("no direct evidence creation",)),
        ("no_claim_creation", ("no claim creation",)),
        ("no_bom_creation", ("no bom creation",)),
        ("no_search_to_bom", ("no search-to-bom",)),
    )
    _require_phrases(combined, checks, issues, required, "docs/live_search_*.md")

    disallowed = (
        ("snippets_are_evidence", "snippets are evidence"),
        ("urls_are_evidence", "urls are evidence"),
        ("rank_is_authority", "rank is authority"),
        ("direct_source_creation_allowed", "direct source creation is allowed"),
        ("direct_evidence_creation_allowed", "direct evidence creation is allowed"),
        ("claim_creation_allowed", "claim creation is allowed"),
        ("bom_creation_allowed", "bom creation is allowed"),
    )
    for name, phrase in disallowed:
        _add_check(checks, issues, name, phrase not in combined, "docs/live_search_*.md", "live search planning document implies an unsafe candidate boundary")
    return _group("candidate_only_checks", checks, issues)


def check_provenance_language(root: Path | str) -> dict[str, Any]:
    """Verify docs require future search result provenance metadata."""
    combined = _combined_live_search_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("provenance_metadata_required", ("provenance metadata is required",)),
        ("search_run_id_required", ("search_run_id",)),
        ("search_query_required", ("search_query",)),
        ("target_device_context_required", ("target_device_context",)),
        ("operator_label_required", ("operator_id", "operator label")),
        ("requested_at_required", ("requested_at",)),
        ("search_provider_required", ("search_provider",)),
        ("provider_mode_required", ("provider_mode",)),
        ("live_search_enabled_required", ("live_search_enabled",)),
        ("network_access_required", ("network_access",)),
        ("result_id_required", ("result_id",)),
        ("rank_required", ("rank",)),
        ("result_title_required", ("result_title",)),
        ("result_url_required", ("result_url",)),
        ("result_snippet_required", ("result_snippet",)),
        ("result_timestamp_required", ("result_timestamp",)),
        ("retrieval_notes_required", ("retrieval_notes",)),
        ("provider_metadata_hash_required", ("provider_metadata_hash",)),
        ("provenance_status_required", ("provenance_status",)),
        ("evidence_status_required", ("evidence_status: not_evidence",)),
        ("source_status_required", ("source_status: not_source",)),
        ("qualification_required", ("qualification_required: true",)),
        ("cache_required", ("cache_required: true",)),
        ("audit_required", ("audit_required: true",)),
        ("metadata_not_evidence", ("provenance metadata is not evidence",)),
    )
    _require_phrases(combined, checks, issues, required, "docs/live_search_result_provenance.md")
    return _group("provenance_checks", checks, issues)


def check_no_live_search_runtime_enabled(root: Path | str) -> dict[str, Any]:
    """Scan scripts for live search, network, provider, and forbidden boundary markers."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    affected_paths: list[str] = []
    for path in _iter_script_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        text = _read_text(path)
        lowered = text.lower()
        for marker, marker_kind in RUNTIME_MARKERS + CLI_MARKERS:
            if marker in text or marker.lower() in lowered:
                if _is_allowed_blocked_adapter_marker(relative, marker, marker_kind):
                    continue
                affected_paths.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed in Step 48 planning.", relative))
                break
        if any(term in text for term in BOUNDARY_TERMS):
            affected_paths.append(relative)
            issues.append(_issue("policy_boundary_marker", "process-boundary marker is not allowed in live search planning runtime.", relative))
    _add_check(checks, issues, "no_live_search_runtime_markers", not affected_paths, "scripts", "live search/network/provider runtime marker found")
    return _group("runtime_checks", checks, issues, {"affected_paths": sorted(set(affected_paths))})


def check_no_search_api_key_requirements(root: Path | str) -> dict[str, Any]:
    """Verify baseline docs and scripts do not require search provider credentials."""
    root_path = Path(root)
    combined = _combined_live_search_doc_text(root_path)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    _add_check(
        checks,
        issues,
        "baseline_no_api_keys_required",
        "no api keys are required in baseline" in combined,
        "docs/live_search_disabled_by_default_policy.md",
        "baseline no-credential language is missing",
    )
    disallowed_doc_phrases = (
        "baseline requires api keys",
        "api keys are required to run baseline",
        "api key is required to run baseline",
        "search api key is required",
        "provider api key is required",
    )
    for index, phrase in enumerate(disallowed_doc_phrases, start=1):
        _add_check(
            checks,
            issues,
            f"no_required_api_key_phrase:{index}",
            phrase not in combined,
            "docs/live_search_*.md",
            "live search planning document implies baseline credential requirement",
        )

    credential_affected: list[str] = []
    credential_markers = tuple(marker for marker, _kind in RUNTIME_MARKERS if "API" in marker or "KEY" in marker)
    for path in _iter_script_files(root_path):
        text = _read_text(path)
        relative = path.relative_to(root_path).as_posix()
        if any(marker in text for marker in credential_markers):
            credential_affected.append(relative)
    _add_check(checks, issues, "no_search_api_key_markers_in_scripts", not credential_affected, "scripts", "search/provider credential marker found")
    return _group("credential_checks", checks, issues, {"affected_paths": sorted(set(credential_affected))})


def check_existing_mock_search_baseline(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Verify the existing mock search candidate release baseline."""
    root_path = Path(root)
    if not include_baseline:
        return _group("mock_search_baseline_checks", [_check("mock_search_baseline_skipped", True, "include_baseline=false")], [])
    from scripts.web_search_mock_release_check import RELEASE_RECOMMENDATION, run_web_search_mock_release_check

    report_path = root_path / "views" / MOCK_SEARCH_RELEASE_REPORT
    stored = _read_json(report_path)
    checks = [
        _check("mock_search_release_report_exists", report_path.is_file(), f"views/{MOCK_SEARCH_RELEASE_REPORT}"),
        _check("mock_search_release_report_passed", stored.get("passed") is True, f"views/{MOCK_SEARCH_RELEASE_REPORT}"),
        _check("mock_search_release_report_recommends_ready", stored.get("release_recommendation") == RELEASE_RECOMMENDATION, f"views/{MOCK_SEARCH_RELEASE_REPORT}"),
        _run_check("web_search_mock_release_check", lambda: run_web_search_mock_release_check(root_path, include_baseline=False)),
    ]
    return _group_from_checks("mock_search_baseline_checks", checks)


def check_existing_web_v0_2_baseline(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Verify web v0.2 and local check profiles remain stable."""
    root_path = Path(root)
    if not include_baseline:
        return _group("web_v0_2_baseline_checks", [_check("web_v0_2_baseline_skipped", True, "include_baseline=false")], [])
    from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
    from scripts.policy_validator import scan_forbidden_patterns
    from scripts.validation_runner import run_validators
    from scripts.web_v0_2_release_check import RELEASE_RECOMMENDATION, run_web_v0_2_release_check

    report_path = root_path / "views" / WEB_V02_RELEASE_REPORT
    stored = _read_json(report_path)
    checks = [
        _run_check("policy_validator", lambda: scan_forbidden_patterns(root_path)),
        _run_check("validation_runner", lambda: run_validators(root_path)),
        _run_check("check_profiles_fast", lambda: run_fast_checks(root_path)),
        _run_check("check_profiles_web", lambda: run_web_checks(root_path)),
        _run_check("check_profiles_acceptance", lambda: run_acceptance_checks(root_path)),
        _check("web_v0_2_release_report_exists", report_path.is_file(), f"views/{WEB_V02_RELEASE_REPORT}"),
        _check("web_v0_2_release_report_passed", stored.get("passed") is True, f"views/{WEB_V02_RELEASE_REPORT}"),
        _check("web_v0_2_release_report_recommends_ready", stored.get("release_recommendation") == RELEASE_RECOMMENDATION, f"views/{WEB_V02_RELEASE_REPORT}"),
        _run_check("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=False)),
    ]
    return _group_from_checks("web_v0_2_baseline_checks", checks)


def write_live_search_adapter_planning_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write live search planning reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "live_search_adapter_planning_report",
                "audited_object_type": "Live Search Adapter Planning Report",
                "event": "live_search_adapter_planning_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "planning_stage": report_data["planning_stage"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "live_search_adapter_planning_check",
                "reason": "Disabled-by-default live search adapter planning boundaries were checked without enabling live search.",
                "ordering_information": ordering,
                "component": "live_search_adapter_planning_check",
            },
        )
    except AuditRecorderError as error:
        raise LiveSearchAdapterPlanningCheckError(str(error)) from error
    return report_data


def _combined_live_search_doc_text(root: Path | str) -> str:
    root_path = Path(root)
    return " ".join(
        " ".join(_read_text(root_path / relative).lower().split())
        for relative in REQUIRED_LIVE_SEARCH_DOCS
    )


def _require_phrases(
    combined: str,
    checks: list[dict[str, Any]],
    issues: list[dict[str, Any]],
    requirements: Sequence[tuple[str, Sequence[str]]],
    path: str,
) -> None:
    for name, phrases in requirements:
        passed = all(phrase in combined for phrase in phrases)
        _add_check(checks, issues, name, passed, path, "required live search planning language is missing")


def _run_check(name: str, runner: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:  # pragma: no cover - defensive CLI wrapper.
        return {"check_name": name, "status": "failed", "passed": False, "message": str(error), "path": ""}
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": str(report.get("status", "passed" if passed else "failed")),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
        "path": "",
        "details": {
            "blocking_issue_count": len(report.get("blocking_issues", [])),
            "warning_count": len(report.get("warnings", [])),
        },
    }


def _group_from_checks(name: str, checks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    issues = [
        _issue(str(check["check_name"]), str(check.get("message") or "check failed"), str(check.get("path", "")))
        for check in checks
        if not check.get("passed")
    ]
    return _group(name, checks, issues)


def _group(
    name: str,
    checks: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    group: dict[str, Any] = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": [dict(check) for check in checks],
        "blocking_issues": [dict(issue) for issue in issues],
    }
    if extra:
        group.update(extra)
    return group


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str, issue_message: str) -> None:
    checks.append(_check(name, passed, path, issue_message))
    if not passed:
        issues.append(_issue(name, issue_message, path))


def _check(name: str, passed: bool, path: str, failure_message: str = "check failed") -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else failure_message,
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": path, "blocking": True}


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [path for path in sorted(scripts_dir.rglob("*.py")) if path.is_file() and "__pycache__" not in path.parts]


def _is_allowed_blocked_adapter_marker(relative: str, marker: str, marker_kind: str) -> bool:
    """Allow only the Step 49 command that deterministically returns blocked."""
    return (
        relative == "scripts/live_search_adapter.py"
        and marker == "live" + "-search"
        and marker_kind == "live search command marker"
    )


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Live Search Adapter Planning Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: disabled-by-default live search adapter planning check",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- planning_stage: {report['planning_stage']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Check Groups",
    ]
    for group_name in ("documentation_checks", "boundary_checks", "runtime_checks", "baseline_checks"):
        checks = report[group_name]
        failed_count = sum(1 for check in checks if not check.get("passed"))
        lines.append(f"- {group_name}: {len(checks) - failed_count} passed, {failed_count} failed")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue['path']})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_live_search_adapter_planning_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run disabled-by-default live search adapter planning checks.")
    parser.add_argument("--root", default=".", help="Repository root.")
    args = parser.parse_args(argv)
    try:
        result = run_live_search_adapter_planning_check(args.root)
    except LiveSearchAdapterPlanningCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

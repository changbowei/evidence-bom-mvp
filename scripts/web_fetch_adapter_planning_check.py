"""Planning-only checks for a disabled-by-default future web fetch adapter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event


PLANNING_STAGE = "disabled_by_default_web_fetch_adapter"
REPORT_JSON = "web_fetch_adapter_planning_report.json"
REPORT_MD = "web_fetch_adapter_planning_report.md"
REQUIRED_FETCH_DOCS = (
    "docs/web_fetch_adapter_plan.md",
    "docs/web_fetch_safety_boundaries.md",
    "docs/web_fetch_provenance_requirements.md",
    "docs/web_fetch_disabled_by_default_policy.md",
)
RUNTIME_MARKERS = (
    ("requests" + ".get", "network library call"),
    ("urllib" + ".request" + ".urlopen", "network library call"),
    ("ht" + "tpx", "network library marker"),
    ("aio" + "http", "network library marker"),
    ("selen" + "ium", "browser automation marker"),
    ("play" + "wright", "browser automation marker"),
    ("cu" + "rl", "network command marker"),
    ("w" + "get", "network command marker"),
    ("OPEN" + "AI" + "_API" + "_KEY", "provider credential marker"),
    ("ANTHROPIC" + "_API" + "_KEY", "provider credential marker"),
    ("GEMINI" + "_API" + "_KEY", "provider credential marker"),
)


class WebFetchAdapterPlanningCheckError(ValueError):
    """Raised when the web fetch adapter planning report cannot be written."""


def run_web_fetch_adapter_planning_check(root: Path | str) -> dict[str, Any]:
    """Run disabled-by-default web fetch planning checks and write a report."""
    root_path = Path(root)
    documentation = check_required_fetch_docs(root_path)
    disabled = check_disabled_by_default_language(root_path)
    boundaries = check_fetch_boundary_language(root_path)
    provenance = check_fetch_provenance_language(root_path)
    runtime = check_no_fetch_runtime_enabled(root_path)
    live_network = check_no_live_network_patterns(root_path)
    baseline = check_existing_v0_2_baseline(root_path)

    blocking_issues: list[dict[str, Any]] = []
    for group in (documentation, disabled, boundaries, provenance, runtime, live_network, baseline):
        blocking_issues.extend(group.get("blocking_issues", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "planning_stage": PLANNING_STAGE,
        "documentation_checks": documentation["checks"],
        "boundary_checks": disabled["checks"] + boundaries["checks"] + provenance["checks"],
        "runtime_checks": runtime["checks"] + live_network["checks"],
        "baseline_checks": baseline["checks"],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 43 is planning only and does not implement URL fetching.",
            "Future fetch support must be disabled by default and operator-controlled.",
            "Fetched content would be cached Source content only, not Evidence, Claims, or BOM Items.",
        ],
        "next_recommended_step": "Codex Step 44 - Mocked Web Fetch Adapter Skeleton or CLI Demo Walkthrough",
    }
    return write_web_fetch_adapter_planning_report(root_path, report)


def check_required_fetch_docs(root: Path | str) -> dict[str, Any]:
    """Verify the required fetch planning documents exist."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for relative_path in REQUIRED_FETCH_DOCS:
        passed = (root_path / relative_path).is_file()
        _add_check(checks, issues, f"document:{relative_path}", passed, relative_path, "required fetch planning document is missing")
    return _group("documentation_checks", checks, issues)


def check_disabled_by_default_language(root: Path | str) -> dict[str, Any]:
    """Verify docs state that future fetch remains disabled and explicit."""
    combined = _combined_fetch_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("fetch_disabled_by_default", ("disabled by default",)),
        ("explicit_operator_action", ("explicit operator",)),
        ("no_silent_env_enable", ("no environment variable", "silently enable")),
        ("no_live_internet_tests", ("no tests should require live internet",)),
        ("dry_run_required", ("dry-run",)),
        ("mocked_fetch_tests", ("mocked-fetch tests",)),
    )
    _require_phrases(combined, checks, issues, required, "docs/web_fetch_*.md")
    return _group("disabled_by_default_checks", checks, issues)


def check_fetch_boundary_language(root: Path | str) -> dict[str, Any]:
    """Verify docs preserve cache-only and downstream object boundaries."""
    combined = _combined_fetch_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("cache_artifact_only", ("cache artifact", "only")),
        ("fetched_content_not_evidence", ("fetched content is not evidence",)),
        ("untrusted_source_content", ("untrusted source content",)),
        ("prompt_injection_risk", ("prompt injection",)),
        ("no_claim_creation", ("no claim", "creation")),
        ("no_bom_creation", ("no bom", "creation")),
        ("no_automatic_search", ("no automatic search",)),
        ("no_release_fetch", ("release checks", "must", "not", "fetch")),
    )
    _require_phrases(combined, checks, issues, required, "docs/web_fetch_*.md")

    disallowed = (
        ("fetch_creates_evidence", "fetch creates evidence"),
        ("fetch_creates_claims", "fetch creates claims"),
        ("fetch_creates_bom", "fetch creates bom"),
        ("automatic_search_allowed", "automatic search is allowed"),
        ("live_tests_required", "tests require live internet"),
    )
    for name, phrase in disallowed:
        passed = phrase not in combined
        _add_check(checks, issues, name, passed, "docs/web_fetch_*.md", "fetch planning document implies an unsafe shortcut")
    return _group("boundary_checks", checks, issues)


def check_fetch_provenance_language(root: Path | str) -> dict[str, Any]:
    """Verify docs require future provenance and cache metadata."""
    combined = _combined_fetch_doc_text(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    required = (
        ("source_id_required", ("source_id",)),
        ("source_url_required", ("source_url",)),
        ("requested_at_required", ("requested_at",)),
        ("fetched_at_required", ("fetched_at",)),
        ("response_status_required", ("response_status",)),
        ("final_url_required", ("final_url",)),
        ("redirect_chain_required", ("redirect_chain",)),
        ("content_hash_required", ("content_sha256",)),
        ("cache_artifact_required", ("cache_artifact_id",)),
        ("evidence_status_required", ("evidence_status: not_evidence",)),
        ("extraction_status_required", ("extraction_status: not_extracted",)),
        ("metadata_not_evidence", ("fetch metadata is not evidence",)),
    )
    _require_phrases(combined, checks, issues, required, "docs/web_fetch_provenance_requirements.md")
    return _group("provenance_checks", checks, issues)


def check_no_fetch_runtime_enabled(root: Path | str) -> dict[str, Any]:
    """Verify no runtime fetch or provider marker exists in scripts."""
    return check_no_live_network_patterns(root)


def check_no_live_network_patterns(root: Path | str) -> dict[str, Any]:
    """Scan scripts for live network/provider markers."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    affected: list[str] = []
    for path in _iter_script_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        text = _read_text(path)
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                affected.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed in Step 43 planning.", relative))
                break
    checks.append(_check("no_fetch_runtime_markers", not affected, "scripts", "live fetch/provider runtime marker found"))
    return _group("runtime_checks", checks, issues, {"affected_paths": sorted(set(affected))})


def check_existing_v0_2_baseline(root: Path | str) -> dict[str, Any]:
    """Run existing fast/web/acceptance profiles and v0.2 release check."""
    root_path = Path(root)
    from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
    from scripts.policy_validator import scan_forbidden_patterns
    from scripts.validation_runner import run_validators
    from scripts.web_v0_2_release_check import run_web_v0_2_release_check

    checks = [
        _run_check("policy_validator", lambda: scan_forbidden_patterns(root_path)),
        _run_check("validation_runner", lambda: run_validators(root_path)),
        _run_check("check_profiles_fast", lambda: run_fast_checks(root_path)),
        _run_check("check_profiles_web", lambda: run_web_checks(root_path)),
        _run_check("check_profiles_acceptance", lambda: run_acceptance_checks(root_path)),
        _run_check("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=False)),
    ]
    issues = [
        _issue(str(check["check_name"]), "baseline check failed", str(check.get("path", "")))
        for check in checks
        if not check.get("passed")
    ]
    return _group("baseline_checks", checks, issues)


def write_web_fetch_adapter_planning_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write fetch adapter planning reports and append one Audit Event."""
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
                "audited_object": "web_fetch_adapter_planning_report",
                "audited_object_type": "Web Fetch Adapter Planning Report",
                "event": "web_fetch_adapter_planning_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "planning_stage": report_data["planning_stage"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_fetch_adapter_planning_check",
                "reason": "Disabled-by-default web fetch adapter planning boundaries were checked without enabling network runtime.",
                "ordering_information": ordering,
                "component": "web_fetch_adapter_planning_check",
            },
        )
    except AuditRecorderError as error:
        raise WebFetchAdapterPlanningCheckError(str(error)) from error
    return report_data


def _combined_fetch_doc_text(root: Path | str) -> str:
    root_path = Path(root)
    return " ".join(
        " ".join(_read_text(root_path / relative).lower().split())
        for relative in REQUIRED_FETCH_DOCS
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
        _add_check(checks, issues, name, passed, path, "required fetch planning language is missing")


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [path for path in sorted(scripts_dir.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]


def _run_check(name: str, runner: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:  # pragma: no cover - defensive CLI wrapper.
        return {"check_name": name, "status": "failed", "passed": False, "message": str(error), "path": ""}
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": report.get("status", "passed" if passed else "failed"),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
        "path": "",
        "details": {
            "blocking_issue_count": len(report.get("blocking_issues", [])),
            "warning_count": len(report.get("warnings", [])),
        },
    }


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str, issue_message: str) -> None:
    checks.append(_check(name, passed, path, issue_message))
    if not passed:
        issues.append(_issue(name, issue_message, path))


def _group(
    name: str,
    checks: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    group = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": [dict(check) for check in checks],
        "blocking_issues": [dict(issue) for issue in issues],
    }
    if extra:
        group.update(extra)
    return group


def _check(name: str, passed: bool, path: str, failure_message: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else failure_message,
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": path,
        "blocking": True,
    }


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Fetch Adapter Planning Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: disabled-by-default fetch adapter planning checks",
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
        audit_id = f"audit_web_fetch_adapter_planning_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run disabled-by-default web fetch adapter planning checks.")
    parser.add_argument("--root", default=".", help="Repository root.")
    args = parser.parse_args(argv)
    try:
        result = run_web_fetch_adapter_planning_check(args.root)
    except WebFetchAdapterPlanningCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

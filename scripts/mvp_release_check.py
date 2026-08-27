"""MVP release readiness check for the local Evidence BOM foundation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import check_replay_consistency, load_audit_events, validate_audit_sequence
from scripts.fixture_registry import list_fixtures
from scripts.fixture_suite_runner import check_test_device_001_closure
from scripts.multi_fixture_e2e_suite import FIXTURE_IDS, EXPECTED_FIXTURE_STATUS, collect_suite_boundary_status
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


RELEASE_CANDIDATE = "mvp-v0.1"
RELEASE_RECOMMENDATION = "ready_to_tag_mvp_v0.1"
RELEASE_REPORT_JSON = "mvp_release_report.json"
RELEASE_REPORT_MD = "mvp_release_report.md"
REQUIRED_DOCUMENTS = (
    "README.md",
    "docs/usage_guide.md",
    "docs/command_reference.md",
    "docs/mvp_limitations.md",
    "docs/multi_fixture_e2e_suite.md",
    "docs/ai_candidate_generation.md",
    "docs/mvp_release_check.md",
    "docs/release_notes_mvp_v0_1.md",
    "docs/ai_provider_planning_decision.md",
)
REQUIRED_REPORTS = (
    "views/mvp_status_report.json",
    "views/multi_fixture_e2e_report.json",
    "views/fixture_suite_report.json",
    "views/mvp_closure_report.json",
    "views/audit_replay_report.json",
)
CLIENT_FILENAMES = {
    "openai" + "_client.py",
    "llm" + "_client.py",
    "ai" + "_provider" + "_client.py",
    "provider" + "_client.py",
}
API_KEY_MARKERS = (
    "OPENAI" + "_API_KEY",
    "ANTHROPIC" + "_API_KEY",
    "GEMINI" + "_API_KEY",
)
ACTIVE_PROVIDER_MARKERS = (
    '"provider": "' + "openai" + '"',
    '"provider": "' + "anthropic" + '"',
    '"provider": "' + "gemini" + '"',
    "provider = " + '"openai"',
    "provider = " + '"anthropic"',
    "provider = " + '"gemini"',
)
AI_ENABLED_DOC_MARKERS = (
    "real ai extraction is enabled",
    "real ai provider integration is enabled",
    "external ai provider is enabled",
)
BOUNDARY_TERMS = (
    "selected" + "_process",
    "recommended" + "_process",
    "manufacturing" + "_feasibility",
    "process" + "_selection",
    "process" + "_recommendation",
    "reliability" + "_score",
)
BOUNDARY_OBJECT_NAMES = (
    "Process" + "Claim",
    "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity",
)
TRUTH_AUTHORITY_PHRASE = "source" + "_of" + "_truth: true"
API_UI_DB_NAMES = {
    "api",
    "api_server.py",
    "server.py",
    "routes.py",
    "ui",
    "webapp",
    "app.py",
    "database.py",
    "schema.sql",
    "models.sql",
}
SCAN_EXCLUDED_PARTS = {".git", "__pycache__", "tests"}


class MvpReleaseCheckError(ValueError):
    """Raised when release readiness checking cannot complete."""


def run_mvp_release_check(root: Path | str) -> dict[str, Any]:
    """Run MVP v0.1 release-style checks and write a release report."""
    root_path = Path(root)
    documentation_checks = check_release_documentation(root_path)
    report_checks = check_core_reports(root_path)
    multi_fixture = check_multi_fixture_status(root_path)
    ai_provider_status = check_ai_provider_not_enabled(root_path)
    boundary_status = check_forbidden_release_boundaries(root_path)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    audit_status = _audit_replay_status(root_path)
    fixture_suite_status = _report_status(root_path, "views/fixture_suite_report.json")
    closure_status = _closure_status(root_path)

    guardrail_checks = [
        _check("policy_validator", policy_status["passed"], "Policy validator passed."),
        _check("validation_runner", validation_status["passed"], "Validation runner passed."),
        _check("audit_replay", audit_status["passed"], "Audit Replay passed."),
        _check("fixture_suite", fixture_suite_status["passed"], "Fixture suite report passed."),
        _check("multi_fixture_suite", multi_fixture["passed"], "Multi-fixture suite report passed."),
        _check("test_device_001_closure", closure_status["passed"], "Current full fixture closure passed."),
        _check("release_boundaries", boundary_status["passed"], "Release boundary checks passed."),
        _check("ai_provider_not_enabled", ai_provider_status["passed"], "Real provider integration remains disabled."),
    ]

    blocking_issues: list[dict[str, Any]] = []
    for group in (documentation_checks, report_checks, multi_fixture, ai_provider_status, boundary_status):
        blocking_issues.extend(group.get("blocking_issues", []))
    for status in (policy_status, validation_status, audit_status, fixture_suite_status, closure_status):
        if not status["passed"]:
            blocking_issues.append(_issue(status["check_name"], status["message"], status.get("path", "")))
    for check in guardrail_checks:
        if not check["passed"]:
            blocking_issues.append(_issue(check["check_name"], check["message"], "release_check"))

    passed = not blocking_issues
    recommendation = RELEASE_RECOMMENDATION if passed else "do_not_tag_until_blockers_resolved"
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "release_candidate": RELEASE_CANDIDATE,
        "fixture_count": multi_fixture.get("fixture_count", 0),
        "fixtures": multi_fixture.get("fixtures", []),
        "documentation_checks": documentation_checks["checks"],
        "report_checks": report_checks["checks"],
        "guardrail_checks": guardrail_checks,
        "ai_provider_status": {
            "status": ai_provider_status["status"],
            "passed": ai_provider_status["passed"],
            "real_provider_enabled": False if ai_provider_status["passed"] else "blocked",
            "mock_provider_allowed": True,
            "candidate_only": True,
        },
        "readiness_summary": multi_fixture.get("readiness_summary", []),
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Release candidate is a local MVP foundation, not a complete official BOM.",
            "Fixture readiness is expected to remain ready_with_limitations.",
            "Real AI provider integration remains deferred.",
            "Generated views remain read-only summaries of object stores.",
        ],
        "release_recommendation": recommendation,
        "next_recommended_step": "Manual release tag or Codex Step 27 - Disabled-by-default AI Provider Adapter Design",
    }
    return write_mvp_release_report(root_path, report)


def check_release_documentation(root: Path | str) -> dict[str, Any]:
    """Check release-relevant docs and README statements."""
    root_path = Path(root)
    checks = []
    issues = []
    for relative_path in REQUIRED_DOCUMENTS:
        path = root_path / relative_path
        passed = path.is_file()
        checks.append(_check(f"document:{relative_path}", passed, "Required documentation exists.", relative_path))
        if not passed:
            issues.append(_issue("missing_documentation", "Required documentation is missing.", relative_path))

    readme = _read_text(root_path / "README.md")
    readme_has_limit = "not an official complete BOM generator" in readme
    checks.append(_check("readme_scope_statement", readme_has_limit, "README states MVP scope limitation.", "README.md"))
    if not readme_has_limit:
        issues.append(_issue("readme_scope_statement", "README is missing the required MVP scope limitation.", "README.md"))

    return _group_report("documentation_checks", checks, issues)


def check_core_reports(root: Path | str) -> dict[str, Any]:
    """Check required generated report files exist and passed."""
    root_path = Path(root)
    checks = []
    issues = []
    for relative_path in REQUIRED_REPORTS:
        status = _report_status(root_path, relative_path)
        checks.append(_check(f"report:{relative_path}", status["passed"], status["message"], relative_path))
        if not status["passed"]:
            issues.append(_issue("report_not_passed", status["message"], relative_path))
    return _group_report("report_checks", checks, issues)


def check_multi_fixture_status(root: Path | str) -> dict[str, Any]:
    """Check multi-fixture report membership and readiness summaries."""
    root_path = Path(root)
    report = _read_json(root_path / "views" / "multi_fixture_e2e_report.json")
    issues = []
    fixtures = [item for item in report.get("fixtures", []) if isinstance(item, str)]
    readiness_summary = []

    if not report or not report.get("passed"):
        issues.append(_issue("multi_fixture_report", "Multi-fixture report is missing or failed.", "views/multi_fixture_e2e_report.json"))
    missing = [fixture_id for fixture_id in FIXTURE_IDS if fixture_id not in fixtures]
    if missing:
        issues.append(_issue("fixture_membership", "Multi-fixture report is missing expected fixtures.", "views/multi_fixture_e2e_report.json"))

    for fixture in report.get("per_fixture_results", []):
        if not isinstance(fixture, Mapping):
            continue
        readiness = fixture.get("readiness_status")
        status = readiness.get("status") if isinstance(readiness, Mapping) else None
        fixture_id = str(fixture.get("fixture_id", ""))
        summary = {
            "fixture_id": fixture_id,
            "status": status or "missing",
            "expected_status": EXPECTED_FIXTURE_STATUS,
            "passed": status == EXPECTED_FIXTURE_STATUS,
        }
        readiness_summary.append(summary)
        if summary["passed"] is not True:
            issues.append(_issue("fixture_readiness", "Fixture readiness did not match expected limited status.", fixture_id))

    if len(readiness_summary) < len(FIXTURE_IDS):
        issues.append(_issue("readiness_summary", "Readiness summary is incomplete.", "views/multi_fixture_e2e_report.json"))

    passed = not issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_count": len(fixtures),
        "fixtures": fixtures,
        "readiness_summary": readiness_summary,
        "blocking_issues": issues,
    }


def check_ai_provider_not_enabled(root: Path | str) -> dict[str, Any]:
    """Detect real provider integration markers while allowing mock candidates."""
    root_path = Path(root)
    issues = []
    markers = []
    for path in _iter_scanned_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        lower_name = path.name.lower()
        if lower_name in CLIENT_FILENAMES:
            markers.append(relative)
            issues.append(_issue("real_provider_client", "Real provider client file is not allowed in this release.", relative))
            continue
        text = _read_text(path)
        lowered = text.lower()
        if any(marker in text for marker in API_KEY_MARKERS):
            markers.append(relative)
            issues.append(_issue("provider_credential_marker", "Provider credential marker is not allowed in this release.", relative))
        if any(marker in lowered for marker in ACTIVE_PROVIDER_MARKERS):
            markers.append(relative)
            issues.append(_issue("active_provider_marker", "Non-mock provider marker is not allowed in this release.", relative))
        if path.suffix.lower() in {".md", ".txt"} and any(marker in lowered for marker in AI_ENABLED_DOC_MARKERS):
            markers.append(relative)
            issues.append(_issue("enabled_provider_documentation", "Documentation must not claim real provider extraction is enabled.", relative))

    passed = not issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "mock_provider_allowed": True,
        "candidate_only": True,
        "found_marker_paths": sorted(set(markers)),
        "blocking_issues": issues,
    }


def check_forbidden_release_boundaries(root: Path | str) -> dict[str, Any]:
    """Check release boundaries in stores, views, and local surface names."""
    root_path = Path(root)
    issues = []
    affected_paths = []
    for path in _iter_output_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        text = _read_text(path)
        if any(term in text for term in BOUNDARY_TERMS + BOUNDARY_OBJECT_NAMES):
            affected_paths.append(relative)
            issues.append(_issue("release_boundary_text", "Disallowed release-boundary text appears in outputs.", relative))
        if TRUTH_AUTHORITY_PHRASE in text.lower():
            affected_paths.append(relative)
            issues.append(_issue("view_truth_authority", "Generated view claims truth authority.", relative))
    for path in _iter_scanned_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        if any(name in path.name for name in BOUNDARY_OBJECT_NAMES):
            affected_paths.append(relative)
            issues.append(_issue("release_boundary_filename", "Disallowed release-boundary object name appears in a file name.", relative))
    surface_issues = _api_ui_db_surface_issues(root_path)
    issues.extend(surface_issues)
    affected_paths.extend(issue["path"] for issue in surface_issues if issue.get("path"))

    suite_boundary = collect_suite_boundary_status(root_path)
    if not suite_boundary.get("passed"):
        issues.append(_issue("suite_boundary_status", "Suite boundary status failed.", "stores/views"))
        affected_paths.extend(suite_boundary.get("affected_paths", []))

    passed = not issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "affected_paths": sorted(set(affected_paths)),
        "blocking_issues": issues,
    }


def write_mvp_release_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write release reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / RELEASE_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / RELEASE_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "mvp_release_report",
                "audited_object_type": "MVP Release Report",
                "event": "mvp_release_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "release_candidate": report_data["release_candidate"],
                    "release_recommendation": report_data["release_recommendation"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [
                        f"views/{RELEASE_REPORT_JSON}",
                        f"views/{RELEASE_REPORT_MD}",
                    ],
                },
                "trigger": "mvp_release_check",
                "reason": "MVP release readiness check generated a release-style closure report.",
                "ordering_information": ordering,
                "component": "mvp_release_check",
            },
        )
    except AuditRecorderError as error:
        raise MvpReleaseCheckError(str(error)) from error
    return report_data


def _policy_status(root: Path | str) -> dict[str, Any]:
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    report = scan_forbidden_patterns(root, policy_path=policy_path)
    return {
        "check_name": "policy_validator",
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "message": "Policy validator passed." if report.get("passed") else "Policy validator failed.",
        "violation_count": int(report.get("violation_count", 0)),
        "path": "stores/views/scripts",
    }


def _validation_status(root: Path | str) -> dict[str, Any]:
    report = run_validators(root)
    return {
        "check_name": "validation_runner",
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "message": "Validation runner passed." if report.get("passed") else "Validation runner failed.",
        "rule_count": int(report.get("rule_count", 0)),
        "violation_count": int(report.get("violation_count", 0)),
        "path": "stores/views",
    }


def _audit_replay_status(root: Path | str) -> dict[str, Any]:
    events = load_audit_events(root)
    sequence = validate_audit_sequence(root, events)
    consistency = check_replay_consistency(root, events)
    violation_count = len(sequence.get("violations", [])) + len(consistency.get("violations", []))
    passed = violation_count == 0
    return {
        "check_name": "audit_replay",
        "status": "passed" if passed else "failed",
        "passed": passed,
        "message": "Audit Replay passed." if passed else "Audit Replay failed.",
        "violation_count": violation_count,
        "audit_event_count": len(events),
        "path": "stores/audit",
    }


def _closure_status(root: Path | str) -> dict[str, Any]:
    report = check_test_device_001_closure(root)
    passed = bool(report.get("passed"))
    return {
        "check_name": "test_device_001_closure",
        "status": report.get("status", "failed"),
        "passed": passed,
        "message": "Current full fixture closure passed." if passed else "Current full fixture closure failed.",
        "path": "test_device_001",
    }


def _report_status(root: Path, relative_path: str) -> dict[str, Any]:
    data = _read_json(root / relative_path)
    passed = bool(data.get("passed")) if data else False
    return {
        "check_name": relative_path,
        "status": data.get("status", "missing") if data else "missing",
        "passed": passed,
        "message": "Report passed." if passed else "Report is missing or failed.",
        "path": relative_path,
    }


def _group_report(name: str, checks: Sequence[Mapping[str, Any]], issues: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    passed = not issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": list(checks),
        "blocking_issues": list(issues),
    }


def _check(name: str, passed: bool, message: str, path: str = "") -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": message,
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": _sanitize_path(path),
        "blocking": True,
    }


def _sanitize_path(path: str) -> str:
    sanitized = path
    for term in BOUNDARY_TERMS + BOUNDARY_OBJECT_NAMES:
        sanitized = sanitized.replace(term, "[redacted]")
    return sanitized


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _iter_output_files(root: Path) -> list[Path]:
    files = []
    for relative in ("stores", "views"):
        target = root / relative
        if target.exists():
            files.extend(path for path in sorted(target.rglob("*")) if path.is_file())
    return files


def _iter_scanned_files(root: Path) -> list[Path]:
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part in SCAN_EXCLUDED_PARTS for part in relative.parts):
            continue
        if relative.as_posix().startswith("docs/design/"):
            continue
        if relative.as_posix().startswith("policies/"):
            continue
        files.append(path)
    return files


def _api_ui_db_surface_issues(root: Path) -> list[dict[str, Any]]:
    issues = []
    for path in sorted(root.rglob("*")):
        try:
            relative = path.relative_to(root)
        except ValueError:
            continue
        if any(part in SCAN_EXCLUDED_PARTS for part in relative.parts):
            continue
        if relative.as_posix().startswith("docs/"):
            continue
        name = path.name.lower()
        if name in API_UI_DB_NAMES:
            issues.append(_issue("api_ui_database_surface", "Production surface file or directory is not allowed in this release.", relative.as_posix()))
    return issues


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# MVP Release Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: release readiness checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- release_candidate: {report['release_candidate']}",
        f"- fixture_count: {report['fixture_count']}",
        f"- release_recommendation: {report['release_recommendation']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Guardrails",
    ]
    for check in report["guardrail_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Fixture Readiness")
    for item in report["readiness_summary"]:
        lines.append(f"- {item['fixture_id']}: {item['status']}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('path', '')})" for issue in report["blocking_issues"])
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
        audit_id = f"audit_mvp_release_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run MVP release readiness checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_mvp_release_check(args.root)
    except MvpReleaseCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

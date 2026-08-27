"""Local CLI convenience wrapper for Evidence BOM MVP status and checks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.fixture_registry import list_fixtures
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_closure_check import run_mvp_closure_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


MVP_STATUS_REPORT_JSON = "mvp_status_report.json"
MVP_STATUS_REPORT_MD = "mvp_status_report.md"
EXPECTED_FIXTURE_STATUS = "ready_with_limitations"
REPORT_PATHS = (
    "views/readiness_report.md",
    "views/audit_replay_report.md",
    "views/expected_checks_report.md",
    "views/fixture_suite_report.md",
    "views/multi_fixture_e2e_report.md",
    "views/mvp_closure_report.md",
    "views/evidence_bom_view.md",
    "views/source_view.md",
    "views/evidence_view.md",
    "views/claim_view.md",
    "views/bom_item_view.md",
    "views/material_view.md",
    "views/conflict_view.md",
    "views/unknown_gap_view.md",
)


class MvpToolkitError(ValueError):
    """Raised when the MVP toolkit cannot complete a command."""


def collect_mvp_status(root: Path | str) -> dict[str, Any]:
    """Collect current MVP status without writing reports or audit events."""
    root_path = Path(root)
    fixture_summary = list_fixture_summary(root_path)
    report_index = collect_report_index(root_path)
    multi_report = _read_view_json(root_path, "multi_fixture_e2e_report.json")
    fixture_suite_report = _read_view_json(root_path, "fixture_suite_report.json")
    closure_report = _read_view_json(root_path, "mvp_closure_report.json")
    readiness_summary = _readiness_by_fixture(multi_report)
    return {
        "current_phase": _current_phase(root_path),
        "fixture_count": fixture_summary["fixture_count"],
        "fixtures": fixture_summary["fixtures"],
        "report_index": report_index,
        "latest_multi_fixture_suite_status": _status_summary(multi_report),
        "latest_fixture_suite_status": _status_summary(fixture_suite_report),
        "latest_mvp_closure_status": _status_summary(closure_report),
        "readiness_summary_by_fixture": readiness_summary,
        "limitations": [
            "This MVP is a local regression foundation, not an official complete BOM generator.",
            "Fixture readiness is expected to remain ready_with_limitations.",
            "Generated views summarize object stores and must not be edited as truth.",
        ],
    }


def run_core_checks(root: Path | str) -> dict[str, Any]:
    """Run the existing core check/report modules and write MVP status reports."""
    root_path = Path(root)
    fixture_suite = _run_report("fixture_suite", lambda: run_fixture_suite(root_path))
    multi_fixture = _run_report("multi_fixture_e2e_suite", lambda: run_multi_fixture_e2e_suite(root_path))
    closure = _run_report("mvp_closure", lambda: run_mvp_closure_check(root_path, "test_device_001"))
    audit_replay = _run_report("audit_replay", lambda: replay_audit(root_path))
    policy = _policy_status(root_path)
    validation = _validation_status(root_path)

    core_checks = [fixture_suite, multi_fixture, closure, audit_replay, policy, validation]
    blocking_issues = [
        _issue(check["check_name"], check["message"])
        for check in core_checks
        if not check["passed"]
    ]
    report = {
        "status": "passed" if not blocking_issues else "failed",
        "passed": not blocking_issues,
        "current_phase": _current_phase(root_path),
        "fixture_count": len(list_fixtures(root_path)),
        "fixtures": list_fixtures(root_path),
        "core_checks": core_checks,
        "report_index": collect_report_index(root_path),
        "limitations": [
            "Core checks summarize the current MVP state and do not make official BOM completeness claims.",
            "Fixture readiness is expected to remain ready_with_limitations.",
            "Toolkit checks do not directly create Source, Evidence, Claim, BOM, Unknown, Gap, Conflict, or Review objects.",
        ],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "next_recommended_step": "Codex Step 26 - MVP Release Tag / AI Provider Planning Decision",
    }
    return write_mvp_status_report(root_path, report)


def list_fixture_summary(root: Path | str) -> dict[str, Any]:
    """Return fixture ids and count."""
    fixtures = list_fixtures(root)
    return {
        "fixture_count": len(fixtures),
        "fixtures": fixtures,
    }


def collect_report_index(root: Path | str) -> dict[str, Any]:
    """List expected generated reports and views, handling missing files."""
    root_path = Path(root)
    reports = []
    for relative_path in REPORT_PATHS:
        path = root_path / relative_path
        reports.append(
            {
                "path": relative_path,
                "exists": path.is_file(),
                "kind": "report" if "report" in path.name else "view",
            }
        )
    return {
        "report_count": len(reports),
        "available_count": sum(1 for item in reports if item["exists"]),
        "missing_count": sum(1 for item in reports if not item["exists"]),
        "reports": reports,
    }


def write_mvp_status_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write MVP toolkit status reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / MVP_STATUS_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / MVP_STATUS_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "mvp_status_report",
                "audited_object_type": "MVP Status Report",
                "event": "mvp_toolkit_run_checks",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "fixture_count": report_data["fixture_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [
                        f"views/{MVP_STATUS_REPORT_JSON}",
                        f"views/{MVP_STATUS_REPORT_MD}",
                    ],
                },
                "trigger": "mvp_toolkit",
                "reason": "MVP toolkit ran existing checks and wrote a local status report.",
                "ordering_information": ordering,
                "component": "mvp_toolkit",
            },
        )
    except AuditRecorderError as error:
        raise MvpToolkitError(str(error)) from error
    return report_data


def _run_report(name: str, runner: Any) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:  # pragma: no cover - defensive wrapper for CLI use.
        return {
            "check_name": name,
            "status": "failed",
            "passed": False,
            "message": str(error),
        }
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": report.get("status", "passed" if passed else "failed"),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
    }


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
    }


def _current_phase(root: Path) -> str:
    path = root / "docs" / "status" / "PROJECT_STATUS.md"
    if not path.is_file():
        return "unknown"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    for index, line in enumerate(lines):
        if line.strip() == "## Current Phase":
            for following in lines[index + 1 :]:
                stripped = following.strip()
                if stripped:
                    return stripped
    return "unknown"


def _read_view_json(root: Path, filename: str) -> dict[str, Any]:
    path = root / "views" / filename
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _status_summary(report: Mapping[str, Any]) -> dict[str, Any]:
    if not report:
        return {"status": "missing", "passed": False, "available": False}
    return {
        "status": report.get("status", "unknown"),
        "passed": bool(report.get("passed")),
        "available": True,
    }


def _readiness_by_fixture(multi_report: Mapping[str, Any]) -> list[dict[str, Any]]:
    results = []
    for item in multi_report.get("per_fixture_results", []):
        if not isinstance(item, Mapping):
            continue
        readiness = item.get("readiness_status")
        readiness_status = readiness.get("status", "unknown") if isinstance(readiness, Mapping) else "unknown"
        results.append(
            {
                "fixture_id": item.get("fixture_id", ""),
                "readiness_status": readiness_status,
                "expected_status": EXPECTED_FIXTURE_STATUS,
            }
        )
    return results


def _issue(rule: str, message: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "blocking": True,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# MVP Status Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: existing MVP reports and checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- current_phase: {report['current_phase']}",
        f"- fixture_count: {report['fixture_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Core Checks",
    ]
    for check in report["core_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Reports")
    for item in report["report_index"]["reports"]:
        state = "available" if item["exists"] else "missing"
        lines.append(f"- {item['path']}: {state}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']}" for issue in report["blocking_issues"])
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
        audit_id = f"audit_mvp_toolkit_run_checks_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evidence BOM MVP local toolkit.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--root", default=".")

    checks_parser = subparsers.add_parser("run-checks")
    checks_parser.add_argument("--root", default=".")

    fixtures_parser = subparsers.add_parser("list-fixtures")
    fixtures_parser.add_argument("--root", default=".")

    reports_parser = subparsers.add_parser("report-index")
    reports_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            result = collect_mvp_status(args.root)
        elif args.command == "run-checks":
            result = run_core_checks(args.root)
        elif args.command == "list-fixtures":
            result = list_fixture_summary(args.root)
        else:
            result = collect_report_index(args.root)
    except MvpToolkitError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())

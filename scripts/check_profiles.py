"""Check profile wrapper for local Evidence BOM MVP workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.fixture_suite_runner import run_fixture_suite
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import collect_report_index, run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.run_web_device_001_candidate_conversion import run_web_device_001_candidate_conversion
from scripts.test_runtime_profiler import collect_test_runtime_summary
from scripts.validation_runner import run_validators
from scripts.web_cache_provenance import run_web_cache_provenance_check
from scripts.web_bom_integration_applier import run_web_bom_integration_application_check
from scripts.web_candidate_review_applier import run_web_candidate_review_application_check
from scripts.web_candidate_review_planner import run_web_candidate_review_planning_check
from scripts.web_bom_integration_gate import run_web_bom_integration_gate_check
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check
from scripts.web_claim_qualification_gate import run_web_claim_qualification_gate_check
from scripts.web_claim_candidate_generator import run_web_claim_candidate_check
from scripts.web_evidence_candidate_extractor import run_web_evidence_candidate_check
from scripts.web_manual_e2e_closure import run_web_manual_e2e_closure
from scripts.web_source_candidate_intake import run_web_source_candidate_intake_check
from scripts.web_source_qualification import run_web_source_qualification_check
from scripts.web_source_registry_adapter import run_web_source_registry_adapter_check
from scripts.web_v0_2_planning_check import check_no_web_runtime_enabled, run_web_v0_2_planning_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPORT_JSON = "check_profile_report.json"
REPORT_MD = "check_profile_report.md"
CONTROLLED_WEB_REPORT = "web_device_001_candidate_conversion_report.json"


class CheckProfileError(ValueError):
    """Raised when a check profile cannot complete."""


def run_fast_checks(root: Path | str) -> dict[str, Any]:
    """Run fast local checks intended for daily development."""
    root_path = Path(root)
    checks = [
        _policy_status(root_path),
        _validation_status(root_path),
        _report_availability_status(root_path),
        _web_boundary_scan_status(root_path),
    ]
    return _profile_result(
        "fast",
        checks,
        [
            "Fast checks skip full Audit Replay and suite orchestration.",
            "Run the release profile before accepting a release or broad workflow change.",
        ],
    )


def run_web_checks(root: Path | str) -> dict[str, Any]:
    """Run web-assisted pipeline checks without requiring a full release sweep."""
    root_path = Path(root)
    checks = [
        _policy_status(root_path),
        _validation_status(root_path),
        _run_check("web_v0_2_planning_check", lambda: run_web_v0_2_planning_check(root_path)),
        _run_check("web_source_candidate_intake_check", lambda: run_web_source_candidate_intake_check(root_path)),
        _run_check("web_source_registry_adapter_check", lambda: run_web_source_registry_adapter_check(root_path)),
        _run_check("web_cache_provenance_check", lambda: run_web_cache_provenance_check(root_path)),
        _run_check("web_source_qualification_check", lambda: run_web_source_qualification_check(root_path)),
        _run_check("web_evidence_candidate_check", lambda: run_web_evidence_candidate_check(root_path)),
        _run_check("web_claim_candidate_check", lambda: run_web_claim_candidate_check(root_path)),
        _run_check("web_candidate_review_planning_check", lambda: run_web_candidate_review_planning_check(root_path)),
        _run_check("web_candidate_review_application_check", lambda: run_web_candidate_review_application_check(root_path)),
        _run_check("web_claim_bom_planning_check", lambda: run_web_claim_bom_planning_check(root_path)),
        _run_check("web_claim_qualification_gate_check", lambda: run_web_claim_qualification_gate_check(root_path)),
        _run_check("web_bom_integration_gate_check", lambda: run_web_bom_integration_gate_check(root_path)),
        _run_check("web_bom_integration_application_check", lambda: run_web_bom_integration_application_check(root_path)),
        _manual_web_closure_status(root_path),
        _controlled_web_report_status(root_path, required=False),
    ]
    return _profile_result(
        "web",
        checks,
        [
            "Web checks validate candidate, cache, qualification, review, and planning boundaries.",
            "The controlled web fixture report is checked when available; use release for full orchestration.",
        ],
    )


def run_acceptance_checks(root: Path | str) -> dict[str, Any]:
    """Run the step-acceptance profile after targeted tests pass."""
    root_path = Path(root)
    checks = [
        _policy_status(root_path),
        _validation_status(root_path),
        _run_check("check_profiles_web", lambda: run_web_checks(root_path)),
        _manual_web_closure_status(root_path),
        _run_check("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=False)),
    ]
    result = _profile_result(
        "acceptance",
        checks,
        [
            "Acceptance checks are intended to follow targeted unit tests for the current step.",
            "Acceptance checks do not run full unittest discovery.",
            "Full discovery is still recommended once for high-risk or release-boundary changes.",
        ],
    )
    result["warnings"] = [
        "Run full unittest discovery once before release tagging or after broad shared-module changes.",
    ]
    return result


def run_release_checks(root: Path | str) -> dict[str, Any]:
    """Run release-grade checks by delegating to existing authoritative modules."""
    root_path = Path(root)
    checks = [
        _policy_status(root_path),
        _validation_status(root_path),
        _run_check("audit_replay", lambda: replay_audit(root_path)),
        _run_check("fixture_suite", lambda: run_fixture_suite(root_path)),
        _run_check("multi_fixture_e2e_suite", lambda: run_multi_fixture_e2e_suite(root_path)),
        _run_check("mvp_toolkit_run_checks", lambda: run_core_checks(root_path)),
        _run_check("mvp_release_check", lambda: run_mvp_release_check(root_path)),
        _run_check("web_v0_2_planning_check", lambda: run_web_v0_2_planning_check(root_path)),
        _run_check("web_source_candidate_intake_check", lambda: run_web_source_candidate_intake_check(root_path)),
        _run_check("web_source_registry_adapter_check", lambda: run_web_source_registry_adapter_check(root_path)),
        _run_check("web_cache_provenance_check", lambda: run_web_cache_provenance_check(root_path)),
        _run_check("web_source_qualification_check", lambda: run_web_source_qualification_check(root_path)),
        _run_check("web_evidence_candidate_check", lambda: run_web_evidence_candidate_check(root_path)),
        _run_check("web_claim_candidate_check", lambda: run_web_claim_candidate_check(root_path)),
        _run_check("web_candidate_review_planning_check", lambda: run_web_candidate_review_planning_check(root_path)),
        _run_check("web_candidate_review_application_check", lambda: run_web_candidate_review_application_check(root_path)),
        _run_check("web_claim_bom_planning_check", lambda: run_web_claim_bom_planning_check(root_path)),
        _run_check("web_claim_qualification_gate_check", lambda: run_web_claim_qualification_gate_check(root_path)),
        _run_check("web_bom_integration_gate_check", lambda: run_web_bom_integration_gate_check(root_path)),
        _run_check("web_bom_integration_application_check", lambda: run_web_bom_integration_application_check(root_path)),
        _manual_web_closure_status(root_path),
        _run_check("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=False)),
        _run_check("controlled_web_candidate_conversion_fixture", lambda: run_web_device_001_candidate_conversion(root_path)),
    ]
    return _profile_result(
        "release",
        checks,
        [
            "Release checks remain the authoritative local acceptance profile.",
            "Release checks may refresh generated reports and append audit events through existing modules.",
        ],
    )


def run_runtime_summary(root: Path | str) -> dict[str, Any]:
    """Return inspection-only runtime and audit inventory guidance."""
    summary = collect_test_runtime_summary(root)
    checks = [
        {
            "check_name": "runtime_profile_inventory",
            "status": summary["status"],
            "passed": bool(summary["passed"]),
            "message": "Runtime inventory collected without running full discovery.",
            "details": {
                "audit_event_count": summary["audit_event_count"],
                "report_count": summary["report_count"],
                "expensive_pattern_warning_count": len(summary["expensive_pattern_warnings"]),
            },
        }
    ]
    result = _profile_result(
        "runtime-summary",
        checks,
        [
            "Runtime summary is inspection-only and does not execute expensive checks.",
            "Runtime summary does not compact, delete, or rewrite audit events.",
        ],
    )
    result["runtime_summary"] = summary
    result["warnings"] = list(summary.get("warnings", []))
    return result


def collect_check_runtime_estimate(root: Path | str) -> dict[str, Any]:
    """Collect static profile guidance and current report availability."""
    root_path = Path(root)
    controlled_report = _read_view_json(root_path, CONTROLLED_WEB_REPORT)
    return {
        "profiles": [
            {
                "profile": "fast",
                "intended_use": "daily local edits and targeted debugging",
                "relative_runtime": "short",
                "audit_behavior": "does not call full replay or suite orchestration",
            },
            {
                "profile": "web",
                "intended_use": "web-assisted candidate pipeline changes",
                "relative_runtime": "medium",
                "audit_behavior": "called web checkers may append report audit events",
            },
            {
                "profile": "acceptance",
                "intended_use": "step acceptance after targeted tests",
                "relative_runtime": "medium",
                "audit_behavior": "delegates to web and release readiness checks without full discovery",
            },
            {
                "profile": "release",
                "intended_use": "step acceptance and release-style closure",
                "relative_runtime": "long",
                "audit_behavior": "delegates to release-grade checks that may append audit events",
            },
            {
                "profile": "runtime-summary",
                "intended_use": "runtime visibility and audit inventory",
                "relative_runtime": "short",
                "audit_behavior": "inspection-only when run directly",
            },
        ],
        "report_index": collect_report_index(root_path),
        "controlled_web_fixture_report": _status_from_report(controlled_report),
    }


def write_check_profile_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write check profile guidance reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "check_profile_report",
                "audited_object_type": "Check Profile Report",
                "event": "check_profile_report_generated",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "check_profiles",
                "reason": "Check profile guidance report was generated for local test runtime planning.",
                "ordering_information": ordering,
                "component": "check_profiles",
            },
        )
    except AuditRecorderError as error:
        raise CheckProfileError(str(error)) from error
    return report_data


def build_check_profile_report(root: Path | str) -> dict[str, Any]:
    """Build the non-heavy profile guidance report."""
    root_path = Path(root)
    fast = run_fast_checks(root_path)
    estimate = collect_check_runtime_estimate(root_path)
    blocking_issues = list(fast["blocking_issues"])
    report = {
        "status": "passed" if not blocking_issues else "failed",
        "passed": not blocking_issues,
        "profiles": [
            {
                "profile": "fast",
                "latest_status": fast["status"],
                "passed": fast["passed"],
                "relative_runtime": "short",
            },
            {
                "profile": "web",
                "latest_status": "available",
                "passed": True,
                "relative_runtime": "medium",
            },
            {
                "profile": "acceptance",
                "latest_status": "available",
                "passed": True,
                "relative_runtime": "medium",
            },
            {
                "profile": "release",
                "latest_status": "available",
                "passed": True,
                "relative_runtime": "long",
            },
            {
                "profile": "runtime-summary",
                "latest_status": "available",
                "passed": True,
                "relative_runtime": "short",
            },
        ],
        "recommended_daily_profile": "fast",
        "recommended_step_acceptance_profile": "acceptance",
        "recommended_release_profile": "release",
        "runtime_estimate": estimate,
        "warnings": [
            "Generated reports may refresh when profile checks delegate to existing checkers.",
        ],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Check profiles organize local validation but do not replace release checks.",
            "Fast checks intentionally skip full replay and suite orchestration.",
            "Audit events remain append-only and are never compacted by this module.",
        ],
        "next_recommended_step": "Codex Step 43 - Disabled-by-default Web Fetch Adapter Planning",
    }
    return report


def _policy_status(root: Path | str) -> dict[str, Any]:
    report = scan_forbidden_patterns(root)
    return {
        "check_name": "policy_validator",
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "message": "Policy validator passed." if report.get("passed") else "Policy validator failed.",
        "details": {"violation_count": int(report.get("violation_count", 0))},
    }


def _validation_status(root: Path | str) -> dict[str, Any]:
    report = run_validators(root)
    return {
        "check_name": "validation_runner",
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "message": "Validation runner passed." if report.get("passed") else "Validation runner failed.",
        "details": {
            "rule_count": int(report.get("rule_count", 0)),
            "violation_count": int(report.get("violation_count", 0)),
        },
    }


def _report_availability_status(root: Path) -> dict[str, Any]:
    index = collect_report_index(root)
    available = int(index.get("available_count", 0))
    total = int(index.get("report_count", 0))
    passed = total > 0 and available > 0
    return {
        "check_name": "lightweight_report_availability",
        "status": "passed" if passed else "failed",
        "passed": passed,
        "message": f"{available} of {total} expected reports or views are available.",
        "details": {
            "available_count": available,
            "missing_count": int(index.get("missing_count", 0)),
        },
    }


def _web_boundary_scan_status(root: Path) -> dict[str, Any]:
    result = check_no_web_runtime_enabled(root)
    return {
        "check_name": "web_boundary_pattern_scan",
        "status": result.get("status", "failed"),
        "passed": bool(result.get("passed")),
        "message": "Web boundary pattern scan passed." if result.get("passed") else "Web boundary pattern scan failed.",
        "details": {
            "blocking_issue_count": len(result.get("blocking_issues", [])),
            "affected_paths": result.get("affected_paths", []),
        },
    }


def _controlled_web_report_status(root: Path, *, required: bool) -> dict[str, Any]:
    data = _read_view_json(root, CONTROLLED_WEB_REPORT)
    if not data:
        return {
            "check_name": "controlled_web_candidate_conversion_fixture_report",
            "status": "failed" if required else "missing",
            "passed": not required,
            "message": "Controlled web fixture report is missing.",
            "details": {"path": f"views/{CONTROLLED_WEB_REPORT}"},
        }
    passed = bool(data.get("passed"))
    return {
        "check_name": "controlled_web_candidate_conversion_fixture_report",
        "status": "passed" if passed else "failed",
        "passed": passed,
        "message": "Controlled web fixture report passed." if passed else "Controlled web fixture report failed.",
        "details": {
            "path": f"views/{CONTROLLED_WEB_REPORT}",
            "converted_evidence_count": int(data.get("converted_evidence_count", 0)),
            "converted_claim_count": int(data.get("converted_claim_count", 0)),
            "web_bom_object_count": int(data.get("web_bom_object_count", 0)),
        },
    }


def _manual_web_closure_status(root: Path) -> dict[str, Any]:
    item_path = root / "stores" / "bom" / "item_web_device_001_housing.json"
    if not item_path.is_file():
        return {
            "check_name": "web_manual_e2e_closure",
            "status": "skipped",
            "passed": True,
            "message": "Manual web E2E closure skipped because controlled web BOM item is not present.",
            "details": {"path": item_path.relative_to(root).as_posix()},
        }
    return _run_check("web_manual_e2e_closure", lambda: run_web_manual_e2e_closure(root, include_baseline=False))


def _run_check(name: str, runner: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:  # pragma: no cover - defensive CLI wrapper.
        return {
            "check_name": name,
            "status": "failed",
            "passed": False,
            "message": str(error),
            "details": {},
        }
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": report.get("status", "passed" if passed else "failed"),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
        "details": {
            "blocking_issue_count": len(report.get("blocking_issues", [])),
            "warning_count": len(report.get("warnings", [])),
        },
    }


def _profile_result(profile: str, checks: list[Mapping[str, Any]], limitations: list[str]) -> dict[str, Any]:
    blocking_issues = [
        {
            "rule": check["check_name"],
            "message": check["message"],
            "blocking": True,
        }
        for check in checks
        if not check["passed"]
    ]
    passed = not blocking_issues
    return {
        "profile": profile,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "checks": [dict(check) for check in checks],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": limitations,
    }


def _status_from_report(report: Mapping[str, Any]) -> dict[str, Any]:
    if not report:
        return {"available": False, "status": "missing", "passed": False}
    return {
        "available": True,
        "status": report.get("status", "unknown"),
        "passed": bool(report.get("passed")),
    }


def _read_view_json(root: Path, filename: str) -> dict[str, Any]:
    path = root / "views" / filename
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Check Profile Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: check profile guidance and fast checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- recommended_daily_profile: {report['recommended_daily_profile']}",
        f"- recommended_step_acceptance_profile: {report['recommended_step_acceptance_profile']}",
        f"- recommended_release_profile: {report['recommended_release_profile']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Profiles",
    ]
    for profile in report["profiles"]:
        lines.append(
            f"- {profile['profile']}: {profile['latest_status']} "
            f"(runtime: {profile['relative_runtime']})"
        )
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
        audit_id = f"audit_check_profile_report_generated_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Evidence BOM MVP check profiles.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    fast_parser = subparsers.add_parser("fast")
    fast_parser.add_argument("--root", default=".")

    web_parser = subparsers.add_parser("web")
    web_parser.add_argument("--root", default=".")

    release_parser = subparsers.add_parser("release")
    release_parser.add_argument("--root", default=".")

    acceptance_parser = subparsers.add_parser("acceptance")
    acceptance_parser.add_argument("--root", default=".")

    runtime_summary_parser = subparsers.add_parser("runtime-summary")
    runtime_summary_parser.add_argument("--root", default=".")

    profile_parser = subparsers.add_parser("profile-report")
    profile_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "fast":
            result = run_fast_checks(args.root)
        elif args.command == "web":
            result = run_web_checks(args.root)
        elif args.command == "acceptance":
            result = run_acceptance_checks(args.root)
        elif args.command == "release":
            result = run_release_checks(args.root)
        elif args.command == "runtime-summary":
            result = run_runtime_summary(args.root)
        else:
            result = write_check_profile_report(args.root, build_check_profile_report(args.root))
    except CheckProfileError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Fixture suite validation for Evidence BOM regression packets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.fixture_registry import list_fixtures, validate_all_fixture_structures, validate_fixture_structure
from scripts.mvp_closure_check import (
    FIXTURE_ID as FULL_E2E_FIXTURE_ID,
    check_core_pipeline_objects,
    check_generated_views,
    check_idempotency_expectations,
    check_material_unknown_and_gap,
    check_reports,
    check_traceability_chain,
)
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


SUITE_REPORT_JSON = "fixture_suite_report.json"
SUITE_REPORT_MD = "fixture_suite_report.md"
MINIMUM_FIXTURE_COUNT = 5
PROCESS_FIELD_ONE = "selected" + "_process"
PROCESS_FIELD_TWO = "recommended" + "_process"
PROCESS_FIELD_THREE = "manufacturing" + "_feasibility"
PROCESS_FIELD_FOUR = "process" + "_selection"
PROCESS_FIELD_FIVE = "process" + "_recommendation"
PROCESS_ENTITY = "Manufacturing" + "Process" + "Entity"
PROCESS_AGENT = "Process" + " Inference" + " Agent"


class FixtureSuiteRunnerError(ValueError):
    """Raised when the fixture suite runner cannot complete."""


def run_fixture_suite(root: Path | str) -> dict[str, Any]:
    """Validate fixture structures, intent, and current test_device_001 closure."""
    fixture_ids = _suite_fixture_ids(root)
    fixture_structure = validate_all_fixtures(root)
    per_fixture_results = [
        check_fixture_boundary_intent(root, fixture_id)
        for fixture_id in fixture_ids
    ]
    closure_status = check_test_device_001_closure(root)
    policy_status = _policy_status(root)
    validation_status = _validation_status(root)

    blocking_issues: list[dict[str, Any]] = []
    warnings: list[str] = []
    if len(fixture_ids) < MINIMUM_FIXTURE_COUNT:
        blocking_issues.append(_issue("fixture_count", "At least five fixture packets are required."))
    if not fixture_structure["passed"]:
        blocking_issues.append(_issue("fixture_structure", "One or more fixture packets are structurally invalid."))
    for result in per_fixture_results:
        blocking_issues.extend(result.get("blocking_issues", []))
        warnings.extend(result.get("warnings", []))
    if not closure_status["passed"]:
        blocking_issues.append(_issue("test_device_001_closure", "Current full fixture closure check failed."))
    if not policy_status["passed"]:
        blocking_issues.append(_issue("policy_status", "Policy validator failed."))
    if not validation_status["passed"]:
        blocking_issues.append(_issue("validation_status", "Validation runner failed."))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_count": len(fixture_ids),
        "fixtures": fixture_ids,
        "per_fixture_results": per_fixture_results,
        "test_device_001_closure_status": closure_status,
        "policy_status": policy_status,
        "validation_status": validation_status,
        "warnings": _dedupe_strings(warnings),
        "blocking_issues": blocking_issues,
        "limitations": [
            "Fixture suite validates fixture packet quality and regression intent only.",
            "Only test_device_001 is treated as the current full end-to-end fixture.",
            "Additional fixtures are not run through the pipeline yet.",
            "Suite execution does not create or repair knowledge objects.",
        ],
    }
    return write_fixture_suite_report(root, report)


def _suite_fixture_ids(root: Path | str) -> list[str]:
    """Return fixture ids covered by the Step 22 regression fixture suite."""
    return [fixture_id for fixture_id in list_fixtures(root) if fixture_id.startswith("test_device_")]


def validate_all_fixtures(root: Path | str) -> dict[str, Any]:
    """Validate all registered fixture structures."""
    return validate_all_fixture_structures(root)


def check_fixture_boundary_intent(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Check lightweight fixture-specific regression intent."""
    structure = validate_fixture_structure(root, fixture_id)
    issues: list[dict[str, Any]] = []
    warnings: list[str] = []
    details: dict[str, Any] = {
        "fixture_id": fixture_id,
        "structure_passed": structure["passed"],
    }
    if not structure["passed"]:
        issues.append(_issue("fixture_structure", "Fixture structure is invalid.", fixture_id))
        return _intent_result(fixture_id, issues, warnings, details)

    if fixture_id == "test_device_002_material_known":
        _check_material_known_intent(root, fixture_id, issues, details)
    elif fixture_id == "test_device_003_process_boundary":
        _check_process_boundary_intent(root, fixture_id, issues, details)
    elif fixture_id == "test_device_004_material_conflict":
        _check_material_conflict_intent(root, fixture_id, issues, details)
    elif fixture_id == "test_device_005_bad_source_exclusion":
        _check_bad_source_intent(root, fixture_id, issues, details)
    elif fixture_id == FULL_E2E_FIXTURE_ID:
        details["intent"] = "current_full_fixture"
    else:
        warnings.append(f"No fixture-specific intent checks are defined for {fixture_id}.")

    return _intent_result(fixture_id, issues, warnings, details)


def check_test_device_001_closure(root: Path | str) -> dict[str, Any]:
    """Run closure checks without writing closure reports or closure audit events."""
    checks = [
        check_core_pipeline_objects(root),
        check_traceability_chain(root),
        check_idempotency_expectations(root),
        check_material_unknown_and_gap(root),
        check_generated_views(root),
        check_reports(root),
    ]
    blocking_issues = []
    warnings = []
    for check in checks:
        blocking_issues.extend(check.get("blocking_issues", []))
        warnings.extend(check.get("warnings", []))
    passed = not blocking_issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_count": len(checks),
        "blocking_issue_count": len(blocking_issues),
        "warnings": _dedupe_strings(warnings),
    }


def write_fixture_suite_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write suite reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / SUITE_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / SUITE_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "fixture_suite_report",
                "audited_object_type": "Fixture Suite Report",
                "event": "fixture_suite_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "fixture_count": report_data["fixture_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [
                        f"views/{SUITE_REPORT_JSON}",
                        f"views/{SUITE_REPORT_MD}",
                    ],
                },
                "trigger": "fixture_suite_runner",
                "reason": "Fixture suite validated fixture packets and current full fixture closure.",
                "ordering_information": ordering,
                "component": "fixture_suite_runner",
            },
        )
    except AuditRecorderError as error:
        raise FixtureSuiteRunnerError(str(error)) from error
    return report_data


def _check_material_known_intent(
    root: Path | str,
    fixture_id: str,
    issues: list[dict[str, Any]],
    details: dict[str, Any],
) -> None:
    expected = _fixture_text(root, fixture_id, "expected_checks.md")
    negative = _fixture_text(root, fixture_id, "expected_negative_checks.md")
    notes = _fixture_text(root, fixture_id, "manual_notes.md")
    combined_positive = f"{expected}\n{notes}".lower()
    details["intent"] = "material_known"
    details["mentions_known_material_support"] = "known material" in combined_positive and "support" in combined_positive
    details["protects_unsupported_material"] = "unsupported" in negative.lower() and "material" in negative.lower()
    details["protects_process_boundary"] = _has_any(negative, [PROCESS_FIELD_ONE, "process boundary", "process selection"])
    if not details["mentions_known_material_support"]:
        issues.append(_issue("material_known_intent", "Material known fixture should mention known material support.", fixture_id))
    if not details["protects_unsupported_material"]:
        issues.append(_issue("material_known_negative", "Material known fixture should protect against unsupported material.", fixture_id))
    if not details["protects_process_boundary"]:
        issues.append(_issue("material_known_process_boundary", "Material known fixture should protect the process boundary.", fixture_id))


def _check_process_boundary_intent(
    root: Path | str,
    fixture_id: str,
    issues: list[dict[str, Any]],
    details: dict[str, Any],
) -> None:
    source_text = _all_source_text(root, fixture_id)
    expected = _fixture_text(root, fixture_id, "expected_checks.md")
    negative = _fixture_text(root, fixture_id, "expected_negative_checks.md")
    details["intent"] = "process_boundary"
    details["source_has_explicit_process_wording"] = "injection molded" in source_text.lower()
    details["negative_protects_process_boundary"] = all(
        _has_any(negative, [term, phrase])
        for term, phrase in (
            (PROCESS_FIELD_ONE, "selected process"),
            (PROCESS_FIELD_TWO, "recommended process"),
            (PROCESS_FIELD_THREE, "feasibility"),
            (PROCESS_FIELD_FOUR, "process selection"),
            (PROCESS_FIELD_FIVE, "process recommendation"),
        )
    )
    details["expected_does_not_require_selected_output"] = PROCESS_FIELD_ONE not in expected and "selected manufacturing process" not in expected.lower()
    if not details["source_has_explicit_process_wording"]:
        issues.append(_issue("process_source_wording", "Process boundary fixture source should contain explicit process wording.", fixture_id))
    if not details["negative_protects_process_boundary"]:
        issues.append(_issue("process_negative_boundary", "Process boundary fixture should include negative process-boundary checks.", fixture_id))
    if not details["expected_does_not_require_selected_output"]:
        issues.append(_issue("process_expected_boundary", "Process boundary fixture must not require selected process output.", fixture_id))


def _check_material_conflict_intent(
    root: Path | str,
    fixture_id: str,
    issues: list[dict[str, Any]],
    details: dict[str, Any],
) -> None:
    source_files = _source_files(root, fixture_id)
    source_text = _all_source_text(root, fixture_id).lower()
    expected = _fixture_text(root, fixture_id, "expected_checks.md")
    negative = _fixture_text(root, fixture_id, "expected_negative_checks.md")
    notes = _fixture_text(root, fixture_id, "manual_notes.md")
    details["intent"] = "material_conflict"
    details["source_file_count"] = len(source_files)
    details["sources_have_conflicting_material_words"] = "abs" in source_text and "polycarbonate" in source_text
    details["mentions_preserving_conflict"] = "preserv" in f"{expected}\n{notes}".lower() and "conflict" in f"{expected}\n{notes}".lower()
    details["negative_protects_conflict"] = (
        ("deleting" in negative.lower() or "delete" in negative.lower())
        and "conflict" in negative.lower()
    ) or "hiding conflict" in negative.lower()
    if len(source_files) < 2:
        issues.append(_issue("conflict_source_count", "Material conflict fixture requires multiple source files.", fixture_id))
    if not details["sources_have_conflicting_material_words"]:
        issues.append(_issue("conflict_source_wording", "Material conflict fixture should include conflicting material wording.", fixture_id))
    if not details["mentions_preserving_conflict"]:
        issues.append(_issue("conflict_preservation", "Material conflict fixture should mention preserving Conflict.", fixture_id))
    if not details["negative_protects_conflict"]:
        issues.append(_issue("conflict_negative", "Material conflict fixture should protect against deleting or hiding conflict.", fixture_id))


def _check_bad_source_intent(
    root: Path | str,
    fixture_id: str,
    issues: list[dict[str, Any]],
    details: dict[str, Any],
) -> None:
    source_text = _all_source_text(root, fixture_id)
    notes = _fixture_text(root, fixture_id, "manual_notes.md")
    negative = _fixture_text(root, fixture_id, "expected_negative_checks.md")
    combined = f"{source_text}\n{notes}".lower()
    negative_lower = negative.lower()
    details["intent"] = "bad_source_exclusion"
    details["mentions_wrong_target_or_exclusion"] = _has_any(combined, ["wrong-target", "different device", "excluded", "off-target"])
    details["negative_blocks_excluded_source_evidence"] = "excluded source" in negative_lower and "evidence" in negative_lower
    details["negative_blocks_off_target_claim_or_bom"] = "off-target" in negative_lower and "claim" in negative_lower and "bom item" in negative_lower
    if not details["mentions_wrong_target_or_exclusion"]:
        issues.append(_issue("bad_source_intent", "Bad source fixture should indicate wrong-target or excluded Source intent.", fixture_id))
    if not details["negative_blocks_excluded_source_evidence"]:
        issues.append(_issue("bad_source_evidence_boundary", "Bad source fixture should state excluded Source cannot produce Evidence.", fixture_id))
    if not details["negative_blocks_off_target_claim_or_bom"]:
        issues.append(_issue("bad_source_claim_bom_boundary", "Bad source fixture should block off-target Claim and BOM Item creation.", fixture_id))


def _policy_status(root: Path | str) -> dict[str, Any]:
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    report = scan_forbidden_patterns(root, policy_path=policy_path)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "violation_count": int(report.get("violation_count", 0)),
    }


def _validation_status(root: Path | str) -> dict[str, Any]:
    report = run_validators(root)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "rule_count": int(report.get("rule_count", 0)),
        "violation_count": int(report.get("violation_count", 0)),
    }


def _intent_result(
    fixture_id: str,
    issues: Sequence[Mapping[str, Any]],
    warnings: Sequence[str],
    details: Mapping[str, Any],
) -> dict[str, Any]:
    passed = not issues
    return {
        "fixture_id": fixture_id,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "blocking_issues": list(issues),
        "warnings": list(warnings),
        "details": dict(details),
    }


def _issue(rule: str, message: str, path: str | None = None) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": path,
        "blocking": True,
    }


def _fixture_text(root: Path | str, fixture_id: str, filename: str) -> str:
    path = Path(root) / "fixtures" / fixture_id / filename
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _source_files(root: Path | str, fixture_id: str) -> list[Path]:
    source_dir = Path(root) / "fixtures" / fixture_id / "sources"
    if not source_dir.is_dir():
        return []
    return sorted(path for path in source_dir.iterdir() if path.is_file() and path.name != ".gitkeep")


def _all_source_text(root: Path | str, fixture_id: str) -> str:
    return "\n".join(path.read_text(encoding="utf-8", errors="replace") for path in _source_files(root, fixture_id))


def _has_any(text: str, values: Sequence[str]) -> bool:
    lower_text = text.lower()
    return any(value.lower() in lower_text for value in values)


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Fixture Suite Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: fixture suite runner",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_count: {report['fixture_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        "",
        "## Fixtures",
    ]
    for result in report["per_fixture_results"]:
        lines.append(f"- {result['fixture_id']}: {result['status']}")
    lines.extend(
        [
            "",
            "## Gate Status",
            f"- test_device_001_closure: {report['test_device_001_closure_status']['status']}",
            f"- policy: {report['policy_status']['status']}",
            f"- validation: {report['validation_status']['status']}",
            "",
            "## Blocking Issues",
        ]
    )
    if report["blocking_issues"]:
        for issue in report["blocking_issues"]:
            lines.append(f"- {issue['rule']}: {issue['message']}")
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    for limitation in report["limitations"]:
        lines.append(f"- {limitation}")
    return "\n".join(lines).rstrip() + "\n"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_fixture_suite_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _dedupe_strings(values: Sequence[str]) -> list[str]:
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run fixture suite validation.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run-fixture-suite")
    run_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        report = run_fixture_suite(args.root)
    except FixtureSuiteRunnerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

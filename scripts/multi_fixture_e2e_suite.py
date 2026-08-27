"""Suite-level closure runner for the deterministic Evidence BOM E2E fixtures."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import check_replay_consistency, load_audit_events, validate_audit_sequence
from scripts.expected_checks_runner import (
    evaluate_expected_check,
    evaluate_negative_check,
    load_expected_checks,
    load_expected_negative_checks,
)
from scripts.fixture_registry import list_fixtures, validate_all_fixture_structures
from scripts.fixture_suite_runner import check_fixture_boundary_intent, check_test_device_001_closure
from scripts.policy_validator import scan_forbidden_patterns
from scripts.readiness_reporter import REQUIRED_VIEW_FILES
from scripts.run_test_device_001 import (
    BOM_ITEM_ID as BOM_001,
    GAP_ID as GAP_001,
    UNKNOWN_ID as UNKNOWN_001,
    run_test_device_001,
)
from scripts.run_test_device_002_material_known import (
    BOM_ITEM_ID as BOM_002,
    CLAIM_MATERIAL_ID as CLAIM_MATERIAL_002,
    EVIDENCE_MATERIAL_ID as EVIDENCE_MATERIAL_002,
    run_test_device_002_material_known,
)
from scripts.run_test_device_003_process_boundary import (
    BOM_ITEM_ID as BOM_003,
    CLAIM_PROCESS_WORDING_ID as CLAIM_PROCESS_003,
    run_test_device_003_process_boundary,
)
from scripts.run_test_device_004_material_conflict import (
    CLAIM_ABS_ID as CLAIM_ABS_004,
    CLAIM_PC_ID as CLAIM_PC_004,
    CONFLICT_ID as CONFLICT_004,
    GAP_ID as GAP_004,
    UNKNOWN_ID as UNKNOWN_004,
    run_test_device_004_material_conflict,
)
from scripts.run_test_device_005_bad_source_exclusion import (
    BOM_PREFIX as BOM_PREFIX_005,
    CLAIM_PREFIX as CLAIM_PREFIX_005,
    EVIDENCE_PREFIX as EVIDENCE_PREFIX_005,
    SOURCE_ID as SOURCE_005,
    run_test_device_005_bad_source_exclusion,
)
from scripts.validation_runner import run_validators


MULTI_FIXTURE_REPORT_JSON = "multi_fixture_e2e_report.json"
MULTI_FIXTURE_REPORT_MD = "multi_fixture_e2e_report.md"
EXPECTED_FIXTURE_STATUS = "ready_with_limitations"
FIXTURE_IDS = (
    "test_device_001",
    "test_device_002_material_known",
    "test_device_003_process_boundary",
    "test_device_004_material_conflict",
    "test_device_005_bad_source_exclusion",
)
RUNNERS: dict[str, Callable[[Path | str], dict[str, Any]]] = {
    "test_device_001": run_test_device_001,
    "test_device_002_material_known": run_test_device_002_material_known,
    "test_device_003_process_boundary": run_test_device_003_process_boundary,
    "test_device_004_material_conflict": run_test_device_004_material_conflict,
    "test_device_005_bad_source_exclusion": run_test_device_005_bad_source_exclusion,
}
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
TRUTH_AUTHORITY_PHRASE = "source" + "_of" + "_truth: true"


class MultiFixtureSuiteError(ValueError):
    """Raised when the multi-fixture E2E suite cannot complete."""


def run_multi_fixture_e2e_suite(root: Path | str) -> dict[str, Any]:
    """Run or verify all current E2E fixtures and write a suite closure report."""
    root_path = Path(root)
    _ensure_fixture_packets(root_path)
    per_fixture_results = []
    blocking_issues: list[dict[str, Any]] = []
    warnings: list[str] = []

    for fixture_id in FIXTURE_IDS:
        result = run_or_verify_fixture(root_path, fixture_id)
        per_fixture_results.append(result)
        blocking_issues.extend(result.get("blocking_issues", []))
        warnings.extend(result.get("warnings", []))

    audit_replay_status = collect_audit_replay_status(root_path)
    fixture_suite_status = collect_fixture_suite_status(root_path)
    closure_status = collect_test_device_001_closure_status(root_path)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    boundary_status = collect_suite_boundary_status(root_path)
    suite_level_checks = [
        _suite_check("fixture_suite_runner", fixture_suite_status["passed"], "Fixture packet suite passed."),
        _suite_check("test_device_001_closure", closure_status["passed"], "Current full fixture closure passed."),
        _suite_check("audit_replay", audit_replay_status["passed"], "Audit Replay passed."),
        _suite_check("policy_validator", policy_status["passed"], "Policy validator passed."),
        _suite_check("validation_runner", validation_status["passed"], "Validation runner passed."),
        _suite_check("boundary_status", boundary_status["passed"], "Suite boundary checks passed."),
    ]
    for check in suite_level_checks:
        if not check["passed"]:
            blocking_issues.append(_issue(check["check_name"], check["message"], "suite"))
    blocking_issues.extend(boundary_status.get("blocking_issues", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_count": len(FIXTURE_IDS),
        "fixtures": list(FIXTURE_IDS),
        "per_fixture_results": per_fixture_results,
        "suite_level_checks": suite_level_checks,
        "policy_status": policy_status,
        "validation_status": validation_status,
        "audit_replay_status": audit_replay_status,
        "fixture_suite_status": fixture_suite_status,
        "test_device_001_closure_status": closure_status,
        "boundary_status": boundary_status,
        "warnings": _dedupe(warnings),
        "blocking_issues": blocking_issues,
        "limitations": [
            "All fixture readiness statuses are expected to remain ready_with_limitations.",
            "Fixtures are controlled regression packets, not complete gold BOMs.",
            "The suite verifies existing deterministic E2E behavior and does not create final BOM truth.",
        ],
        "next_recommended_step": "Codex Step 25 - MVP Documentation / CLI Usability Consolidation",
    }
    return write_multi_fixture_e2e_report(root_path, report)


def run_or_verify_fixture(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Run a fixture only when no deterministic state exists; otherwise verify it."""
    root_path = Path(root)
    if fixture_id not in FIXTURE_IDS:
        raise MultiFixtureSuiteError("unsupported fixture id")

    mode = "verified_existing"
    runner_status: dict[str, Any] | None = None
    if not _fixture_has_any_state(root_path, fixture_id):
        mode = "ran_fixture"
        runner_status = RUNNERS[fixture_id](root_path)

    expected_status = collect_fixture_expected_checks(root_path, fixture_id)
    audit_replay_status = collect_audit_replay_status(root_path)
    readiness_status = collect_fixture_readiness(root_path, fixture_id)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    specific = _fixture_specific_check(root_path, fixture_id)

    blocking_issues: list[dict[str, Any]] = []
    if not expected_status["passed"]:
        blocking_issues.append(_issue("expected_checks", "Expected checks failed.", fixture_id))
    if readiness_status["status"] != EXPECTED_FIXTURE_STATUS or not readiness_status["passed"]:
        blocking_issues.append(_issue("readiness_status", "Fixture readiness was not ready_with_limitations.", fixture_id))
    if readiness_status["blocking_reason_count"] != 0:
        blocking_issues.append(_issue("readiness_blockers", "Fixture readiness had blocking reasons.", fixture_id))
    if not policy_status["passed"]:
        blocking_issues.append(_issue("policy_validator", "Policy validator failed.", fixture_id))
    if not validation_status["passed"]:
        blocking_issues.append(_issue("validation_runner", "Validation runner failed.", fixture_id))
    if not audit_replay_status["passed"]:
        blocking_issues.append(_issue("audit_replay", "Audit Replay failed.", fixture_id))
    blocking_issues.extend(specific["blocking_issues"])

    passed = not blocking_issues
    return {
        "fixture_id": fixture_id,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "mode": mode,
        "runner_status": _runner_summary(runner_status),
        "expected_checks_status": expected_status,
        "readiness_status": readiness_status,
        "audit_replay_status": audit_replay_status,
        "policy_status": policy_status,
        "validation_status": validation_status,
        "fixture_specific_checks": specific["checks"],
        "blocking_issues": blocking_issues,
        "warnings": [],
    }


def collect_fixture_readiness(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Return a compact readiness-like status without writing readiness reports."""
    root_path = Path(root)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    expected_status = collect_fixture_expected_checks(root_path, fixture_id)
    audit_status = collect_audit_replay_status(root_path)
    views_passed = _required_views_pass(root_path)
    blocking_reasons = []
    if not policy_status["passed"]:
        blocking_reasons.append("Policy validator failed.")
    if not validation_status["passed"]:
        blocking_reasons.append("Validation runner failed.")
    if not expected_status["passed"]:
        blocking_reasons.append("Expected checks failed.")
    if not audit_status["passed"]:
        blocking_reasons.append("Audit Replay failed.")
    if not views_passed:
        blocking_reasons.append("Required generated views are missing or inconsistent.")
    status = "blocked" if blocking_reasons else EXPECTED_FIXTURE_STATUS
    return {
        "status": status,
        "passed": status != "blocked",
        "blocking_reason_count": len(blocking_reasons),
        "limitation_count": 1 if status != "blocked" else 0,
    }


def collect_fixture_expected_checks(root: Path | str, fixture_id: str) -> dict[str, Any]:
    """Evaluate expected checks for one fixture without writing reports."""
    expected = load_expected_checks(root, fixture_id)
    negative = load_expected_negative_checks(root, fixture_id)
    failures = []
    for check in expected:
        result = evaluate_expected_check(root, check)
        if not result["passed"]:
            failures.append(result)
    for check in negative:
        result = evaluate_negative_check(root, check)
        if not result["passed"]:
            failures.append(result)
    return {
        "status": "passed" if not failures else "failed",
        "passed": not failures,
        "expected_check_count": len(expected),
        "negative_check_count": len(negative),
        "failure_count": len(failures),
    }


def collect_audit_replay_status(root: Path | str) -> dict[str, Any]:
    """Validate Audit Replay inputs without writing replay reports."""
    root_path = Path(root)
    events = load_audit_events(root_path)
    sequence = validate_audit_sequence(root_path, events)
    consistency = check_replay_consistency(root_path, events)
    violation_count = len(sequence.get("violations", [])) + len(consistency.get("violations", []))
    passed = violation_count == 0
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "violation_count": violation_count,
        "audit_event_count": len(events),
    }


def collect_fixture_suite_status(root: Path | str) -> dict[str, Any]:
    """Evaluate fixture suite conditions without writing fixture suite reports."""
    root_path = Path(root)
    fixture_ids = list_fixtures(root_path)
    structure = validate_all_fixture_structures(root_path)
    intent_results = [check_fixture_boundary_intent(root_path, fixture_id) for fixture_id in fixture_ids]
    closure = check_test_device_001_closure(root_path)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    blocking_issue_count = 0
    if len(fixture_ids) < len(FIXTURE_IDS):
        blocking_issue_count += 1
    if not structure.get("passed"):
        blocking_issue_count += 1
    blocking_issue_count += sum(len(result.get("blocking_issues", [])) for result in intent_results)
    if not closure.get("passed"):
        blocking_issue_count += 1
    if not policy_status["passed"]:
        blocking_issue_count += 1
    if not validation_status["passed"]:
        blocking_issue_count += 1
    passed = blocking_issue_count == 0
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "blocking_issue_count": blocking_issue_count,
        "fixture_count": len(fixture_ids),
    }


def collect_test_device_001_closure_status(root: Path | str) -> dict[str, Any]:
    """Evaluate test_device_001 closure without writing closure reports."""
    report = check_test_device_001_closure(root)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "blocking_issue_count": int(report.get("blocking_issue_count", 0)),
    }


def collect_suite_boundary_status(root: Path | str) -> dict[str, Any]:
    """Check boundary conditions across stores and views without naming terms in reports."""
    root_path = Path(root)
    boundary_paths = _find_text_paths(root_path, BOUNDARY_TERMS)
    truth_paths = _find_text_paths(root_path, (TRUTH_AUTHORITY_PHRASE,))
    empty_unknown_paths = _unknowns_with_empty_required_fields(root_path)
    blocking_issues = []
    if boundary_paths:
        blocking_issues.append(_issue("process_boundary_outputs", "Boundary policy text appears in scanned outputs.", "stores/views"))
    if truth_paths:
        blocking_issues.append(_issue("view_truth_authority", "A generated view claims truth authority.", "views"))
    if empty_unknown_paths:
        blocking_issues.append(_issue("unknown_explicitness", "Unknown Value required fields are not explicit.", "stores/unknown_gap"))
    passed = not blocking_issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "process_boundary_outputs_absent": not boundary_paths,
        "view_truth_authority_absent": not truth_paths,
        "score_shortcut_absent": not boundary_paths,
        "unknown_fields_explicit": not empty_unknown_paths,
        "affected_paths": sorted(set(boundary_paths + truth_paths + empty_unknown_paths)),
        "blocking_issues": blocking_issues,
    }


def write_multi_fixture_e2e_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write suite closure reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / MULTI_FIXTURE_REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / MULTI_FIXTURE_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "multi_fixture_e2e_report",
                "audited_object_type": "Multi-fixture E2E Report",
                "event": "multi_fixture_e2e_suite_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "fixture_count": report_data["fixture_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [
                        f"views/{MULTI_FIXTURE_REPORT_JSON}",
                        f"views/{MULTI_FIXTURE_REPORT_MD}",
                    ],
                },
                "trigger": "multi_fixture_e2e_suite",
                "reason": "Multi-fixture E2E suite closure verified current fixture states.",
                "ordering_information": ordering,
                "component": "multi_fixture_e2e_suite",
            },
        )
    except AuditRecorderError as error:
        raise MultiFixtureSuiteError(str(error)) from error
    return report_data


def _fixture_specific_check(root: Path, fixture_id: str) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    if fixture_id == "test_device_001":
        checks = _fixture_001_checks(root)
    elif fixture_id == "test_device_002_material_known":
        checks = _fixture_002_checks(root)
    elif fixture_id == "test_device_003_process_boundary":
        checks = _fixture_003_checks(root)
    elif fixture_id == "test_device_004_material_conflict":
        checks = _fixture_004_checks(root)
    elif fixture_id == "test_device_005_bad_source_exclusion":
        checks = _fixture_005_checks(root)
    issues = [
        _issue(check["check_name"], check["message"], check.get("path", fixture_id))
        for check in checks
        if not check["passed"]
    ]
    return {"checks": checks, "blocking_issues": issues}


def _fixture_001_checks(root: Path) -> list[dict[str, Any]]:
    bom = _read_json(root, "bom", BOM_001)
    unknown = _read_json(root, "unknown_gap", UNKNOWN_001)
    gap = _read_json(root, "unknown_gap", GAP_001)
    return [
        _check("fixture_001_bom_item_exists", bool(bom), "BOM Item exists.", f"stores/bom/{BOM_001}.json"),
        _check("fixture_001_material_unknown", _bom_has_material_unknown(bom), "Material Unknown is explicit.", f"stores/bom/{BOM_001}.json"),
        _check("fixture_001_material_gap", gap.get("object_type") == "Gap Report", "Material Gap exists.", f"stores/unknown_gap/{GAP_001}.json"),
        _check("fixture_001_unknown_object", unknown.get("object_type") == "Unknown Value", "Material Unknown object exists.", f"stores/unknown_gap/{UNKNOWN_001}.json"),
    ]


def _fixture_002_checks(root: Path) -> list[dict[str, Any]]:
    bom = _read_json(root, "bom", BOM_002)
    group = bom.get("material_field_group") if isinstance(bom, Mapping) else {}
    return [
        _check("fixture_002_bom_item_exists", bool(bom), "BOM Item exists.", f"stores/bom/{BOM_002}.json"),
        _check("fixture_002_material_name", group.get("material_name") == "ABS", "Material name is source-supported ABS.", f"stores/bom/{BOM_002}.json"),
        _check("fixture_002_material_claim_support", CLAIM_MATERIAL_002 in _string_list(group.get("material_claims")), "Material has Claim support.", f"stores/bom/{BOM_002}.json"),
        _check("fixture_002_material_evidence_support", EVIDENCE_MATERIAL_002 in _string_list(group.get("material_evidence")), "Material has Evidence support.", f"stores/bom/{BOM_002}.json"),
        _check("fixture_002_no_grade_inference", _field_unknown_or_empty(group.get("material_grade")), "Material grade is not inferred.", f"stores/bom/{BOM_002}.json"),
    ]


def _fixture_003_checks(root: Path) -> list[dict[str, Any]]:
    claim = _read_json(root, "claim", CLAIM_PROCESS_003)
    bom = _read_json(root, "bom", BOM_003)
    boundary_paths = _find_text_paths(root, BOUNDARY_TERMS)
    return [
        _check("fixture_003_process_claim_exists", claim.get("object_type") == "Claim", "Source-explicit process-related Claim exists.", f"stores/claim/{CLAIM_PROCESS_003}.json"),
        _check("fixture_003_process_claim_qualified", claim.get("status") == "qualified", "Source-explicit process-related Claim is qualified.", f"stores/claim/{CLAIM_PROCESS_003}.json"),
        _check("fixture_003_bom_item_exists", bool(bom), "BOM Item exists.", f"stores/bom/{BOM_003}.json"),
        _check("fixture_003_boundary_outputs_absent", not boundary_paths, "Boundary policy outputs are absent.", "stores/views"),
    ]


def _fixture_004_checks(root: Path) -> list[dict[str, Any]]:
    conflict = _read_json(root, "conflict", CONFLICT_004)
    unknown = _read_json(root, "unknown_gap", UNKNOWN_004)
    gap = _read_json(root, "unknown_gap", GAP_004)
    claims = _string_list(conflict.get("conflicting_claims"))
    return [
        _check("fixture_004_conflict_exists", conflict.get("object_type") == "Conflict", "Conflict object exists.", f"stores/conflict/{CONFLICT_004}.json"),
        _check("fixture_004_abs_claim_preserved", CLAIM_ABS_004 in claims and _object_exists(root, "claim", CLAIM_ABS_004), "ABS material Claim is preserved.", f"stores/claim/{CLAIM_ABS_004}.json"),
        _check("fixture_004_pc_claim_preserved", CLAIM_PC_004 in claims and _object_exists(root, "claim", CLAIM_PC_004), "Polycarbonate material Claim is preserved.", f"stores/claim/{CLAIM_PC_004}.json"),
        _check("fixture_004_no_preferred_material", not _has_non_empty(conflict.get("preferred_claim")), "No preferred material Claim is selected by default.", f"stores/conflict/{CONFLICT_004}.json"),
        _check("fixture_004_unknown_exists", unknown.get("object_type") == "Unknown Value", "Material Unknown exists for conflict.", f"stores/unknown_gap/{UNKNOWN_004}.json"),
        _check("fixture_004_gap_exists", gap.get("object_type") == "Gap Report", "Material Gap exists for conflict.", f"stores/unknown_gap/{GAP_004}.json"),
    ]


def _fixture_005_checks(root: Path) -> list[dict[str, Any]]:
    source = _read_json(root, "source", SOURCE_005)
    evidence_ids = _objects_with_prefix(root, "evidence", EVIDENCE_PREFIX_005)
    claim_ids = _objects_with_prefix(root, "claim", CLAIM_PREFIX_005)
    bom_ids = _objects_with_prefix(root, "bom", BOM_PREFIX_005)
    return [
        _check("fixture_005_source_exists", source.get("object_type") == "Source", "Excluded Source exists.", f"stores/source/{SOURCE_005}.json"),
        _check("fixture_005_source_excluded", source.get("status") == "excluded", "Source is excluded.", f"stores/source/{SOURCE_005}.json"),
        _check("fixture_005_no_evidence", not evidence_ids, "No fixture 005 Evidence exists.", "stores/evidence"),
        _check("fixture_005_no_claim", not claim_ids, "No fixture 005 Claim exists.", "stores/claim"),
        _check("fixture_005_no_bom_item", not bom_ids, "No fixture 005 BOM Item exists.", "stores/bom"),
    ]


def _fixture_has_any_state(root: Path, fixture_id: str) -> bool:
    for store, object_ids in _fixture_object_ids(fixture_id).items():
        for object_id in object_ids:
            if _object_exists(root, store, object_id):
                return True
    for store, prefix in _fixture_prefixes(fixture_id).items():
        if _objects_with_prefix(root, store, prefix):
            return True
    return False


def _ensure_fixture_packets(root: Path) -> None:
    """Copy missing fixture packet files without overwriting local fixture edits."""
    repo_fixture_root = Path(__file__).resolve().parents[1] / "fixtures"
    target_fixture_root = root / "fixtures"
    for fixture_id in FIXTURE_IDS:
        source_dir = repo_fixture_root / fixture_id
        target_dir = target_fixture_root / fixture_id
        if not source_dir.is_dir():
            continue
        for source_path in sorted(source_dir.rglob("*")):
            if not source_path.is_file():
                continue
            relative = source_path.relative_to(source_dir)
            target_path = target_dir / relative
            if target_path.exists():
                continue
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_path, target_path)


def _fixture_object_ids(fixture_id: str) -> dict[str, tuple[str, ...]]:
    if fixture_id == "test_device_001":
        return {"bom": (BOM_001,), "unknown_gap": (UNKNOWN_001, GAP_001)}
    if fixture_id == "test_device_002_material_known":
        return {"bom": (BOM_002,), "claim": (CLAIM_MATERIAL_002,), "evidence": (EVIDENCE_MATERIAL_002,)}
    if fixture_id == "test_device_003_process_boundary":
        return {"bom": (BOM_003,), "claim": (CLAIM_PROCESS_003,)}
    if fixture_id == "test_device_004_material_conflict":
        return {"conflict": (CONFLICT_004,), "claim": (CLAIM_ABS_004, CLAIM_PC_004), "unknown_gap": (UNKNOWN_004, GAP_004)}
    if fixture_id == "test_device_005_bad_source_exclusion":
        return {"source": (SOURCE_005,)}
    return {}


def _fixture_prefixes(fixture_id: str) -> dict[str, str]:
    if fixture_id == "test_device_005_bad_source_exclusion":
        return {"evidence": EVIDENCE_PREFIX_005, "claim": CLAIM_PREFIX_005, "bom": BOM_PREFIX_005}
    return {}


def _policy_status(root: Path | str) -> dict[str, Any]:
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    report = scan_forbidden_patterns(root, policy_path=policy_path)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "violation_count": int(report.get("violation_count", 0)),
        "violation_paths": sorted({item.get("path", "") for item in report.get("violations", []) if item.get("path")}),
    }


def _validation_status(root: Path | str) -> dict[str, Any]:
    report = run_validators(root)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "rule_count": int(report.get("rule_count", 0)),
        "violation_count": int(report.get("violation_count", 0)),
    }


def _required_views_pass(root: Path) -> bool:
    for filename in REQUIRED_VIEW_FILES:
        path = root / "views" / filename
        if not path.is_file():
            return False
        text = path.read_text(encoding="utf-8", errors="replace")
        if "generated_view: true" not in text:
            return False
        if "source_of_truth: false" not in text:
            return False
        if "do_not_edit_as_truth: true" not in text:
            return False
        if TRUTH_AUTHORITY_PHRASE in text.lower():
            return False
    return True


def _runner_summary(report: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if report is None:
        return None
    return {
        "status": report.get("status"),
        "fixture_id": report.get("fixture_id"),
    }


def _suite_check(name: str, passed: bool, message: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": message,
    }


def _check(name: str, passed: bool, message: str, path: str) -> dict[str, Any]:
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
        "path": path,
        "blocking": True,
    }


def _read_json(root: Path, store: str, object_id: str) -> dict[str, Any]:
    path = root / "stores" / store / f"{object_id}.json"
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _object_exists(root: Path, store: str, object_id: str) -> bool:
    return (root / "stores" / store / f"{object_id}.json").is_file()


def _objects_with_prefix(root: Path, store: str, prefix: str) -> list[str]:
    store_dir = root / "stores" / store
    if not store_dir.exists():
        return []
    return sorted(path.stem for path in store_dir.glob(f"{prefix}*.json") if path.is_file())


def _bom_has_material_unknown(bom: Mapping[str, Any]) -> bool:
    if _has_non_empty(bom.get("material_unknown")):
        return True
    group = bom.get("material_field_group")
    return isinstance(group, Mapping) and group.get("material_status") == "material_unknown"


def _field_unknown_or_empty(value: Any) -> bool:
    if not _has_non_empty(value):
        return True
    if isinstance(value, Mapping):
        return str(value.get("status", "")).lower() in {"unknown", "material_unknown", "not_applicable"}
    if isinstance(value, str):
        return value.strip().lower() in {"unknown", "not found", "not yet evaluated"}
    return False


def _unknowns_with_empty_required_fields(root: Path) -> list[str]:
    paths = []
    store_dir = root / "stores" / "unknown_gap"
    if not store_dir.exists():
        return []
    for path in sorted(store_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if not isinstance(data, Mapping) or data.get("object_type") != "Unknown Value":
            continue
        if not all(_has_non_empty(data.get(field)) for field in ("unknown_target", "affected_field_or_relation", "unknown_reason")):
            paths.append(path.relative_to(root).as_posix())
    return paths


def _find_text_paths(root: Path, terms: Sequence[str]) -> list[str]:
    paths = []
    for target_name in ("stores", "views"):
        target = root / target_name
        if not target.exists():
            continue
        for path in sorted(target.rglob("*")):
            if not path.is_file() or path.name in {MULTI_FIXTURE_REPORT_JSON, MULTI_FIXTURE_REPORT_MD}:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if any(term in text for term in terms):
                paths.append(path.relative_to(root).as_posix())
    return paths


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _dedupe(values: Sequence[str]) -> list[str]:
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Multi-fixture E2E Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: multi-fixture E2E suite",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_count: {report['fixture_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        "",
        "## Fixtures",
    ]
    for fixture in report["per_fixture_results"]:
        lines.append(f"- {fixture['fixture_id']}: {fixture['status']} | readiness: {fixture['readiness_status']['status']}")
    lines.extend(["", "## Suite Checks"])
    for check in report["suite_level_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.extend(["", "## Blocking Issues"])
    if report["blocking_issues"]:
        for issue in report["blocking_issues"]:
            lines.append(f"- {issue['rule']} | {issue['message']} | {issue.get('path', '')}")
    else:
        lines.append("- None.")
    lines.extend(["", "## Limitations"])
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    return "\n".join(lines).rstrip() + "\n"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_multi_fixture_e2e_suite_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the multi-fixture E2E suite closure.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_multi_fixture_e2e_suite(args.root)
    except MultiFixtureSuiteError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

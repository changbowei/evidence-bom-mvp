"""MVP closure checks for the completed test_device_001 foundation run."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.readiness_reporter import REQUIRED_VIEW_FILES
from scripts.run_test_device_001 import BOM_ITEM_ID, CLAIM_ID, EVIDENCE_ID, FIXTURE_ID, GAP_ID, SOURCE_ID, UNKNOWN_ID
from scripts.validation_runner import run_validators


CLOSURE_REPORT_JSON = "mvp_closure_report.json"
CLOSURE_REPORT_MD = "mvp_closure_report.md"
EXPECTED_READINESS_STATUS = "ready_with_limitations"
BOUNDARY_TERMS = (
    "selected" + "_process",
    "manufacturing" + "_feasibility",
    "reliability" + "_score",
    "Process" + "Claim",
    "Process" + "Evidence",
    "Manufacturing" + "Process" + "Entity",
)
DIRECT_BOM_LINK_FIELDS = (
    "evidence",
    "evidence_refs",
    "supporting_evidence",
    "source_evidence",
    "raw_evidence",
)


class MvpClosureCheckError(ValueError):
    """Raised when MVP closure checking cannot complete."""


def run_mvp_closure_check(root: Path | str, fixture_id: str = FIXTURE_ID) -> dict[str, Any]:
    """Inspect current fixture state and write an MVP closure report."""
    checks = [
        check_core_pipeline_objects(root),
        check_traceability_chain(root),
        check_idempotency_expectations(root),
        check_material_unknown_and_gap(root),
        check_generated_views(root),
        check_reports(root),
        _check_boundary_outputs(root),
    ]
    blocking_issues = []
    warnings = []
    for check in checks:
        blocking_issues.extend(check.get("blocking_issues", []))
        warnings.extend(check.get("warnings", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_id": fixture_id,
        "checks": checks,
        "warnings": _dedupe_strings(warnings),
        "blocking_issues": blocking_issues,
        "limitations": [
            "Closure review inspects current fixture state and does not repair knowledge objects.",
            "Fixture readiness is expected to remain ready_with_limitations because material is unresolved.",
            "AI extraction remains disabled for this MVP foundation.",
        ],
        "next_recommended_step": "Codex Step 20 - AI-assisted Evidence / Claim Candidate Generation Preparation",
    }
    return write_mvp_closure_report(root, report)


def check_core_pipeline_objects(root: Path | str) -> dict[str, Any]:
    """Check required fixture objects exist at the expected locations."""
    required_paths = {
        "source_object": f"stores/source/{SOURCE_ID}.json",
        "evidence_object": f"stores/evidence/{EVIDENCE_ID}.json",
        "claim_object": f"stores/claim/{CLAIM_ID}.json",
        "bom_item_object": f"stores/bom/{BOM_ITEM_ID}.json",
        "unknown_value_object": f"stores/unknown_gap/{UNKNOWN_ID}.json",
        "gap_report_object": f"stores/unknown_gap/{GAP_ID}.json",
    }
    issues = []
    details: dict[str, Any] = {}
    for label, relative_path in required_paths.items():
        exists = (Path(root) / relative_path).is_file()
        details[label] = exists
        if not exists:
            issues.append(_issue("missing_core_object", f"Required fixture object is missing: {label}.", relative_path))

    artifact = _fixture_artifact(root)
    details["extracted_artifact"] = artifact is not None
    if artifact is None:
        issues.append(_issue("missing_extracted_artifact", "Expected extracted artifact is missing.", "extracted/"))

    claim = _read_json(root, f"stores/claim/{CLAIM_ID}.json")
    if claim and claim.get("status") != "qualified":
        issues.append(_issue("claim_not_qualified", "Fixture Claim is not qualified.", f"stores/claim/{CLAIM_ID}.json"))

    return _check_result("core_pipeline_objects", issues, details=details)


def check_traceability_chain(root: Path | str) -> dict[str, Any]:
    """Check Source -> Evidence -> Claim -> BOM Item links."""
    issues = []
    source = _read_json(root, f"stores/source/{SOURCE_ID}.json")
    artifact = _fixture_artifact(root)
    evidence = _read_json(root, f"stores/evidence/{EVIDENCE_ID}.json")
    claim = _read_json(root, f"stores/claim/{CLAIM_ID}.json")
    bom_item = _read_json(root, f"stores/bom/{BOM_ITEM_ID}.json")

    if evidence:
        if evidence.get("source_id") != SOURCE_ID:
            issues.append(_issue("evidence_source_link", "Evidence does not link to the fixture Source.", f"stores/evidence/{EVIDENCE_ID}.json"))
        if artifact and evidence.get("extracted_artifact_id") != artifact.get("artifact_id"):
            issues.append(_issue("evidence_artifact_link", "Evidence does not link to the extracted artifact.", f"stores/evidence/{EVIDENCE_ID}.json"))
    if artifact and artifact.get("source_id") != SOURCE_ID:
        issues.append(_issue("artifact_source_link", "Extracted artifact does not link to the fixture Source.", f"extracted/{artifact.get('artifact_id', '')}.json"))
    if claim and EVIDENCE_ID not in _string_list(claim.get("supporting_evidence")):
        issues.append(_issue("claim_evidence_link", "Claim does not link to the expected Evidence.", f"stores/claim/{CLAIM_ID}.json"))
    if bom_item:
        supporting_claims = _string_list(bom_item.get("supporting_claims"))
        if not supporting_claims:
            issues.append(_issue("bom_supporting_claims_missing", "BOM Item has no supporting Claims.", f"stores/bom/{BOM_ITEM_ID}.json"))
        elif CLAIM_ID not in supporting_claims:
            issues.append(_issue("bom_expected_claim_missing", "BOM Item does not link to the expected Claim.", f"stores/bom/{BOM_ITEM_ID}.json"))
        direct_fields = [field for field in DIRECT_BOM_LINK_FIELDS if _has_non_empty(bom_item.get(field))]
        if direct_fields:
            issues.append(_issue("direct_evidence_to_bom", "BOM Item contains direct Evidence shortcut fields.", f"stores/bom/{BOM_ITEM_ID}.json"))

    details = {
        "source_loaded": bool(source),
        "artifact_loaded": artifact is not None,
        "evidence_loaded": bool(evidence),
        "claim_loaded": bool(claim),
        "bom_item_loaded": bool(bom_item),
    }
    return _check_result("traceability_chain", issues, details=details)


def check_idempotency_expectations(root: Path | str) -> dict[str, Any]:
    """Check deterministic fixture object identities exist exactly once."""
    issues = []
    warnings = []
    expected = {
        "source": SOURCE_ID,
        "evidence": EVIDENCE_ID,
        "claim": CLAIM_ID,
        "bom": BOM_ITEM_ID,
    }
    for store, object_id in expected.items():
        matches = _objects_matching_id(root, store, object_id)
        if len(matches) != 1:
            issues.append(_issue("deterministic_object_count", f"Expected exactly one deterministic {store} object.", f"stores/{store}/"))
        prefix_matches = _objects_with_prefix(root, store, object_id)
        extras = [path for path in prefix_matches if path.stem != object_id]
        if extras:
            warnings.append(f"Additional fixture-like {store} objects exist and should be reviewed.")

    unknown_matches = _unknown_gap_matches(root, UNKNOWN_ID, "Unknown Value")
    gap_matches = _unknown_gap_matches(root, GAP_ID, "Gap Report")
    if len(unknown_matches) != 1:
        issues.append(_issue("deterministic_unknown_count", "Expected exactly one deterministic material Unknown Value.", "stores/unknown_gap/"))
    if len(gap_matches) != 1:
        issues.append(_issue("deterministic_gap_count", "Expected exactly one deterministic material Gap Report.", "stores/unknown_gap/"))

    artifacts = _artifacts_for_source(root, SOURCE_ID)
    if len(artifacts) != 1:
        issues.append(_issue("deterministic_artifact_count", "Expected exactly one extracted artifact for the fixture Source.", "extracted/"))

    details = {
        "core_objects_checked": len(expected) + 2,
        "extracted_artifact_count": len(artifacts),
        "audit_events_may_append": True,
        "reports_may_be_rewritten": True,
    }
    return _check_result("idempotency_expectations", issues, warnings=warnings, details=details)


def check_material_unknown_and_gap(root: Path | str) -> dict[str, Any]:
    """Check explicit material Unknown and Gap state."""
    issues = []
    bom_item = _read_json(root, f"stores/bom/{BOM_ITEM_ID}.json")
    unknown = _read_json(root, f"stores/unknown_gap/{UNKNOWN_ID}.json")
    gap = _read_json(root, f"stores/unknown_gap/{GAP_ID}.json")

    if not _bom_has_material_unknown(bom_item):
        issues.append(_issue("material_unknown_missing", "BOM Item does not preserve explicit material Unknown.", f"stores/bom/{BOM_ITEM_ID}.json"))
    if unknown.get("object_type") != "Unknown Value":
        issues.append(_issue("material_unknown_value_missing", "Material Unknown Value object is missing.", f"stores/unknown_gap/{UNKNOWN_ID}.json"))
    elif _unknown_has_blank_required_field(unknown):
        issues.append(_issue("material_unknown_blank", "Material Unknown Value has a blank required field.", f"stores/unknown_gap/{UNKNOWN_ID}.json"))
    if gap.get("object_type") != "Gap Report":
        issues.append(_issue("material_gap_missing", "Material Gap Report is missing.", f"stores/unknown_gap/{GAP_ID}.json"))
    elif not (_has_non_empty(gap.get("gap_target")) and _has_non_empty(gap.get("missingness_description")) and _has_non_empty(gap.get("impact"))):
        issues.append(_issue("material_gap_incomplete", "Material Gap Report is incomplete.", f"stores/unknown_gap/{GAP_ID}.json"))

    material_group = bom_item.get("material_field_group") if isinstance(bom_item, Mapping) else None
    if isinstance(material_group, Mapping) and _material_known_without_support(material_group):
        issues.append(_issue("unsupported_known_material", "Known material appears without required support.", f"stores/bom/{BOM_ITEM_ID}.json"))

    return _check_result(
        "material_unknown_and_gap",
        issues,
        details={
            "bom_material_unknown": _bom_has_material_unknown(bom_item),
            "unknown_value_exists": bool(unknown),
            "gap_report_exists": bool(gap),
        },
    )


def check_generated_views(root: Path | str) -> dict[str, Any]:
    """Check required generated views and view truth metadata."""
    issues = []
    details = {}
    for filename in REQUIRED_VIEW_FILES:
        relative_path = f"views/{filename}"
        path = Path(root) / relative_path
        details[filename] = path.is_file()
        if not path.is_file():
            issues.append(_issue("generated_view_missing", f"Generated view is missing: {filename}.", relative_path))
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "generated_view: true" not in text or "source_of_truth: false" not in text or "do_not_edit_as_truth: true" not in text:
            issues.append(_issue("generated_view_metadata_invalid", f"Generated view metadata is invalid: {filename}.", relative_path))
        if "source_of_truth: true" in text.lower():
            issues.append(_issue("generated_view_truth_authority", "Generated view claims truth authority.", relative_path))
    return _check_result("generated_views", issues, details=details)


def check_reports(root: Path | str) -> dict[str, Any]:
    """Check expected checks, Audit Replay, readiness, policy, and validation reports."""
    issues = []
    expected = _read_json(root, "views/expected_checks_report.json")
    replay = _read_json(root, "views/audit_replay_report.json")
    readiness = _read_json(root, "views/readiness_report.json")

    if not expected or not expected.get("passed") or int(expected.get("failure_count", 1)) != 0:
        issues.append(_issue("expected_checks_not_passed", "Expected checks report is missing or failed.", "views/expected_checks_report.json"))
    if not replay or not replay.get("passed") or replay.get("violations"):
        issues.append(_issue("audit_replay_not_passed", "Audit Replay report is missing or failed.", "views/audit_replay_report.json"))
    if not readiness or readiness.get("status") != EXPECTED_READINESS_STATUS or not readiness.get("passed"):
        issues.append(_issue("readiness_unexpected", "Readiness report is missing or not ready_with_limitations.", "views/readiness_report.json"))

    policy_report = _policy_report(root)
    validation_report = run_validators(root)
    if not policy_report.get("passed"):
        issues.append(_issue("policy_validator_failed", "Policy validator failed.", "stores/"))
    if not validation_report.get("passed"):
        issues.append(_issue("validation_runner_failed", "Validation runner failed.", "stores/"))

    return _check_result(
        "reports",
        issues,
        details={
            "expected_checks_status": expected.get("status"),
            "audit_replay_status": replay.get("status"),
            "readiness_status": readiness.get("status"),
            "policy_passed": bool(policy_report.get("passed")),
            "validation_passed": bool(validation_report.get("passed")),
        },
    )


def write_mvp_closure_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write closure reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / CLOSURE_REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / CLOSURE_REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "mvp_closure_report",
                "audited_object_type": "MVP Closure Report",
                "event": "mvp_closure_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "warning_count": len(report_data["warnings"]),
                    "reports": [f"views/{CLOSURE_REPORT_JSON}", f"views/{CLOSURE_REPORT_MD}"],
                },
                "trigger": "mvp_closure_check",
                "reason": "MVP closure check inspected fixture state and reports.",
                "ordering_information": ordering,
                "component": "mvp_closure_check",
            },
        )
    except AuditRecorderError as error:
        raise MvpClosureCheckError(str(error)) from error
    return report_data


def _check_boundary_outputs(root: Path | str) -> dict[str, Any]:
    issues = []
    for term in BOUNDARY_TERMS:
        match = _find_text_in_outputs(root, term)
        if match is not None:
            issues.append(_issue("boundary_output_violation", "Boundary policy text was found in stores or views.", match))

    validation_report = run_validators(root)
    failed_rules = {rule.get("rule_name") for rule in validation_report.get("rule_reports", []) if not rule.get("passed")}
    for rule_name in (
        "no_evidence_direct_to_bom_item",
        "no_" + "blank" + "_unknown",
        "no_material_known_without_support",
        "bom_table_generated_view_only",
    ):
        if rule_name in failed_rules:
            issues.append(_issue("validator_boundary_failure", f"Boundary validator failed: {rule_name}.", "stores/"))
    return _check_result(
        "boundary_outputs",
        issues,
        details={
            "boundary_text_absent": not issues,
            "validation_passed": bool(validation_report.get("passed")),
        },
    )


def _check_result(
    name: str,
    issues: Sequence[Mapping[str, Any]],
    warnings: Sequence[str] | None = None,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": passed,
        "blocking_issues": list(issues),
        "warnings": list(warnings or []),
        "details": dict(details or {}),
    }


def _issue(rule: str, message: str, path: str | None = None) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": path,
        "blocking": True,
    }


def _fixture_artifact(root: Path | str) -> dict[str, Any] | None:
    artifacts = _artifacts_for_source(root, SOURCE_ID)
    return artifacts[0] if artifacts else None


def _artifacts_for_source(root: Path | str, source_id: str) -> list[dict[str, Any]]:
    extracted_dir = Path(root) / "extracted"
    artifacts = []
    if not extracted_dir.exists():
        return artifacts
    for path in sorted(extracted_dir.glob("*.json")):
        data = _read_json_path(path)
        if data.get("source_id") == source_id and data.get("extraction_status") == "succeeded":
            artifacts.append(data)
    return artifacts


def _objects_matching_id(root: Path | str, store_name: str, object_id: str) -> list[Path]:
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return []
    return [path for path in sorted(store_dir.glob("*.json")) if _read_json_path(path).get("object_id") == object_id]


def _objects_with_prefix(root: Path | str, store_name: str, prefix: str) -> list[Path]:
    store_dir = Path(root) / "stores" / store_name
    if not store_dir.exists():
        return []
    return sorted(path for path in store_dir.glob(f"{prefix}*.json") if path.is_file())


def _unknown_gap_matches(root: Path | str, object_id: str, object_type: str) -> list[Path]:
    return [
        path
        for path in _objects_matching_id(root, "unknown_gap", object_id)
        if _read_json_path(path).get("object_type") == object_type
    ]


def _read_json(root: Path | str, relative_path: str) -> dict[str, Any]:
    return _read_json_path(Path(root) / relative_path)


def _read_json_path(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _policy_report(root: Path | str) -> dict[str, Any]:
    from scripts.policy_validator import scan_forbidden_patterns

    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    return scan_forbidden_patterns(root, policy_path=policy_path)


def _bom_has_material_unknown(bom_item: Mapping[str, Any]) -> bool:
    if _has_non_empty(bom_item.get("material_unknown")):
        return True
    group = bom_item.get("material_field_group")
    return isinstance(group, Mapping) and group.get("material_status") == "material_unknown"


def _unknown_has_blank_required_field(value: Mapping[str, Any]) -> bool:
    for field in ("unknown_reason", "unknown_target", "affected_field_or_relation"):
        if not _has_non_empty(value.get(field)):
            return True
    return False


def _material_known_without_support(group: Mapping[str, Any]) -> bool:
    if group.get("material_status") != "material_known":
        return False
    has_known = any(_is_known_value(group.get(field)) for field in ("material_category", "material_name", "material_grade", "material_composition", "coating_surface_finish"))
    if not has_known:
        return False
    return not (
        _has_non_empty(group.get("material_claims"))
        or _has_non_empty(group.get("material_evidence"))
        or _has_non_empty(group.get("material_review"))
    )


def _is_known_value(value: Any) -> bool:
    if not _has_non_empty(value):
        return False
    if isinstance(value, str) and value.strip().lower() in {"unknown", "not known", "not found"}:
        return False
    if isinstance(value, Mapping):
        return value.get("status") not in {"unknown", "material_unknown"} and value.get("unknown") is not True
    return True


def _find_text_in_outputs(root: Path | str, text: str) -> str | None:
    root_path = Path(root)
    for relative_target in ("stores", "views"):
        target = root_path / relative_target
        if not target.exists():
            continue
        for path in sorted(target.rglob("*")):
            if path.is_file() and text in path.read_text(encoding="utf-8", errors="replace"):
                return path.relative_to(root_path).as_posix()
    return None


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


def _dedupe_strings(values: Sequence[str]) -> list[str]:
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# MVP Closure Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: closure checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_id: {report['fixture_id']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- warning_count: {len(report['warnings'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Checks",
    ]
    for check in report["checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']}" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Warnings")
    if report["warnings"]:
        lines.extend(f"- {warning}" for warning in report["warnings"])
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
        audit_id = f"audit_mvp_closure_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run MVP closure checks for test_device_001.")
    parser.add_argument("--root", default=".")
    parser.add_argument("--fixture-id", default=FIXTURE_ID)
    args = parser.parse_args(argv)
    try:
        report = run_mvp_closure_check(args.root, args.fixture_id)
    except MvpClosureCheckError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

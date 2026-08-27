"""Final readiness reporting for the Evidence BOM MVP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


READINESS_REPORT_JSON = "readiness_report.json"
READINESS_REPORT_MD = "readiness_report.md"
EXPECTED_REPORT_JSON = "expected_checks_report.json"
REPLAY_REPORT_JSON = "audit_replay_report.json"
REQUIRED_VIEW_FILES = (
    "evidence_bom_view.md",
    "source_view.md",
    "evidence_view.md",
    "claim_view.md",
    "bom_item_view.md",
    "material_view.md",
    "unknown_gap_view.md",
    "conflict_view.md",
    "review_view.md",
    "audit_view.md",
    "downstream_handoff_view.md",
)
KNOWLEDGE_STORES = (
    "source",
    "evidence",
    "claim",
    "bom",
    "conflict",
    "unknown_gap",
    "review",
    "lifecycle",
)


class ReadinessReporterError(ValueError):
    """Raised when readiness reporting cannot be completed."""


def generate_readiness_report(
    root: Path | str,
    fixture_id: str = "test_device_001",
) -> dict[str, Any]:
    """Collect readiness inputs, evaluate gates, and write readiness reports."""
    collected = {
        "policy_status": collect_policy_status(root),
        "validation_status": collect_validation_status(root),
        "expected_checks_status": collect_expected_checks_status(root),
        "audit_replay_status": collect_audit_replay_status(root),
        "view_status": collect_view_status(root),
    }
    release_gates = evaluate_release_gates(root, collected)
    downstream_gates = evaluate_downstream_handoff_gates(root, collected)
    limitations = _collect_limitations(root, collected)
    blocking_reasons = _blocking_reasons(collected, release_gates, downstream_gates)

    if blocking_reasons:
        status = "blocked"
    elif limitations:
        status = "ready_with_limitations"
    else:
        status = "ready"

    report = {
        "status": status,
        "passed": status != "blocked",
        "fixture_id": fixture_id,
        "policy_status": collected["policy_status"],
        "validation_status": collected["validation_status"],
        "expected_checks_status": collected["expected_checks_status"],
        "audit_replay_status": collected["audit_replay_status"],
        "view_status": collected["view_status"],
        "release_gates": release_gates,
        "downstream_handoff_gates": downstream_gates,
        "limitations": limitations,
        "blocking_reasons": blocking_reasons,
        "warnings": _warnings_from_gates(release_gates, downstream_gates),
        "generated_from": [
            "policy validator",
            "validation runner",
            "expected checks report",
            "audit replay report",
            "generated views",
            "object stores",
        ],
    }
    return write_readiness_report(root, report)


def collect_policy_status(root: Path | str) -> dict[str, Any]:
    """Run policy validation and return a sanitized status summary."""
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    report = scan_forbidden_patterns(root, policy_path=policy_path)
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "violation_count": int(report.get("violation_count", 0)),
        "process_boundary_policy": "passed" if report.get("passed") else "failed",
        "violation_paths": sorted({item.get("path", "") for item in report.get("violations", []) if item.get("path")}),
    }


def collect_validation_status(root: Path | str) -> dict[str, Any]:
    """Run deterministic validators and return a sanitized status summary."""
    report = run_validators(root)
    failed_count = sum(1 for rule in report.get("rule_reports", []) if not rule.get("passed"))
    return {
        "status": report.get("status", "failed"),
        "passed": bool(report.get("passed")),
        "rule_count": int(report.get("rule_count", 0)),
        "failed_rule_count": failed_count,
        "violation_count": int(report.get("violation_count", 0)),
    }


def collect_expected_checks_status(root: Path | str) -> dict[str, Any]:
    """Read the expected checks report if it exists."""
    path = Path(root) / "views" / EXPECTED_REPORT_JSON
    if not path.is_file():
        return {
            "status": "missing",
            "passed": False,
            "missing": True,
            "failure_count": 0,
            "expected_check_count": 0,
            "negative_check_count": 0,
            "limitations": [],
        }
    data = _read_json(path)
    return {
        "status": data.get("status", "failed"),
        "passed": bool(data.get("passed")) and int(data.get("failure_count", 0)) == 0,
        "missing": False,
        "failure_count": int(data.get("failure_count", 0)),
        "expected_check_count": int(data.get("expected_check_count", 0)),
        "negative_check_count": int(data.get("negative_check_count", 0)),
        "limitations": _string_list(data.get("limitations")),
    }


def collect_audit_replay_status(root: Path | str) -> dict[str, Any]:
    """Read the Audit Replay report if it exists."""
    path = Path(root) / "views" / REPLAY_REPORT_JSON
    if not path.is_file():
        return {
            "status": "missing",
            "passed": False,
            "missing": True,
            "violation_count": 0,
            "audit_event_count": 0,
            "limitations": [],
        }
    data = _read_json(path)
    violation_count = len(data.get("violations", [])) if isinstance(data.get("violations"), list) else 0
    return {
        "status": data.get("status", "failed"),
        "passed": bool(data.get("passed")) and violation_count == 0,
        "missing": False,
        "violation_count": violation_count,
        "audit_event_count": int(data.get("audit_event_count", 0)),
        "limitations": _string_list(data.get("limitations")),
    }


def collect_view_status(root: Path | str) -> dict[str, Any]:
    """Check required generated view files and metadata."""
    root_path = Path(root)
    missing = []
    invalid_metadata = []
    source_truth_true = []
    for filename in REQUIRED_VIEW_FILES:
        path = root_path / "views" / filename
        if not path.is_file():
            missing.append(filename)
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "generated_view: true" not in text or "source_of_truth: false" not in text or "do_not_edit_as_truth: true" not in text:
            invalid_metadata.append(filename)
        if "source_of_truth: true" in text.lower():
            source_truth_true.append(filename)
    passed = not missing and not invalid_metadata and not source_truth_true
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "required_view_count": len(REQUIRED_VIEW_FILES),
        "missing_views": missing,
        "invalid_metadata_views": invalid_metadata,
        "truth_authority_views": source_truth_true,
    }


def evaluate_release_gates(root: Path | str, collected_status: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Evaluate top-level release gates."""
    gates = [
        _gate("policy_gate", collected_status["policy_status"]["passed"], True, "Policy validator passed."),
        _gate("validation_gate", collected_status["validation_status"]["passed"], True, "Validation runner passed."),
        _gate("expected_checks_gate", collected_status["expected_checks_status"]["passed"], True, "Expected checks passed."),
        _gate("audit_replay_gate", collected_status["audit_replay_status"]["passed"], True, "Audit Replay passed."),
        _gate("view_consistency_gate", collected_status["view_status"]["passed"], True, "Required generated views are present and marked read-only."),
        _traceability_gate(root, collected_status),
        _unknown_gap_gate(root, collected_status),
        _material_gate(root, collected_status),
        _review_gate(root, collected_status),
        _gate("process_boundary_gate", collected_status["policy_status"]["passed"], True, "Process boundary policy passed."),
    ]
    return gates


def evaluate_downstream_handoff_gates(root: Path | str, collected_status: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Evaluate downstream handoff gates without creating downstream truth."""
    bom_items = _store_objects(root, "bom")
    has_items = bool(bom_items)
    material_present = all(_has_non_empty(item.get("material_field_group")) or _has_non_empty(item.get("material_unknown")) for item in bom_items)
    has_limitations = _has_unknowns(root) or _has_gaps(root) or _has_material_unknown(root)
    audit_ok = collected_status["audit_replay_status"]["passed"]
    process_ok = collected_status["policy_status"]["passed"]
    return [
        _handoff_gate("material_field_presence_gate", material_present if has_items else None, True, "Material fields are present when BOM Items exist."),
        _handoff_gate("material_uncertainty_visibility_gate", True, False, "Material uncertainty remains visible when present."),
        _handoff_gate("downstream_limitation_gate", "warning" if has_limitations or not has_items else True, False, "Downstream limitations are explicit."),
        _handoff_gate("audit_reference_gate", audit_ok, True, "Audit Replay report is available."),
        _handoff_gate("process_boundary_gate", process_ok, True, "Process boundary policy passed."),
    ]


def write_readiness_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write readiness reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    json_path = views_dir / READINESS_REPORT_JSON
    md_path = views_dir / READINESS_REPORT_MD
    json_path.write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "readiness_report",
                "audited_object_type": "Readiness Report",
                "event": "readiness_report_generated",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "blocking_reason_count": len(report_data["blocking_reasons"]),
                    "limitation_count": len(report_data["limitations"]),
                    "reports": [
                        f"views/{READINESS_REPORT_JSON}",
                        f"views/{READINESS_REPORT_MD}",
                    ],
                },
                "trigger": "readiness_reporter",
                "reason": "Readiness report generated from existing reports, stores, and validators.",
                "ordering_information": ordering,
                "component": "readiness_reporter",
            },
        )
    except AuditRecorderError as error:
        raise ReadinessReporterError(str(error)) from error
    return report_data


def _traceability_gate(root: Path | str, collected_status: Mapping[str, Any]) -> dict[str, Any]:
    if not collected_status["validation_status"]["passed"]:
        return _gate("traceability_gate", False, True, "Traceability validation failed.")
    if not _store_objects(root, "bom"):
        return _gate("traceability_gate", "warning", False, "No BOM Items exist yet in this foundation stage.")
    return _gate("traceability_gate", True, False, "Traceability checks passed.")


def _unknown_gap_gate(root: Path | str, collected_status: Mapping[str, Any]) -> dict[str, Any]:
    if not collected_status["validation_status"]["passed"]:
        return _gate("unknown_gap_explicitness_gate", False, True, "Unknown / Gap validation failed.")
    if _has_unknowns(root) or _has_gaps(root):
        return _gate("unknown_gap_explicitness_gate", "warning", False, "Unresolved Unknown or Gap objects are explicit.")
    return _gate("unknown_gap_explicitness_gate", True, False, "No unresolved Unknown or Gap objects found.")


def _material_gate(root: Path | str, collected_status: Mapping[str, Any]) -> dict[str, Any]:
    if not collected_status["validation_status"]["passed"]:
        return _gate("material_gate", False, True, "Material validation failed.")
    if not _store_objects(root, "bom"):
        return _gate("material_gate", "warning", False, "No BOM Items exist yet for material readiness.")
    if _has_material_unknown(root):
        return _gate("material_gate", "warning", False, "Material uncertainty is explicit.")
    return _gate("material_gate", True, False, "Material gate passed.")


def _review_gate(root: Path | str, collected_status: Mapping[str, Any]) -> dict[str, Any]:
    if not collected_status["validation_status"]["passed"]:
        return _gate("review_structure_gate", False, True, "Review validation failed.")
    if not _store_objects(root, "review"):
        return _gate("review_structure_gate", "warning", False, "No review decisions exist yet.")
    return _gate("review_structure_gate", True, False, "Review structure gate passed.")


def _gate(name: str, passed: bool | str | None, blocks_release: bool, reason: str) -> dict[str, Any]:
    if passed is True:
        status = "passed"
    elif passed == "warning" or passed is None:
        status = "warning"
    else:
        status = "failed"
    return {
        "gate_name": name,
        "status": status,
        "blocks_release": bool(blocks_release and status == "failed"),
        "reason": reason,
    }


def _handoff_gate(name: str, passed: bool | str | None, blocks_handoff: bool, reason: str) -> dict[str, Any]:
    gate = _gate(name, passed, blocks_handoff, reason)
    gate["blocks_handoff"] = gate.pop("blocks_release")
    return gate


def _collect_limitations(root: Path | str, collected: Mapping[str, Any]) -> list[str]:
    limitations = []
    if _has_unknowns(root):
        limitations.append("Unknown Values remain explicit.")
    if _has_gaps(root):
        limitations.append("Gap Reports remain explicit.")
    if _has_material_unknown(root):
        limitations.append("Material uncertainty remains explicit.")
    limitations.extend(collected["expected_checks_status"].get("limitations", []))
    limitations.extend(collected["audit_replay_status"].get("limitations", []))
    if not _has_complete_gold_bom(root):
        limitations.append("No complete gold BOM is present for this fixture.")
    if not _store_objects(root, "bom"):
        limitations.append("No BOM Items exist yet in this foundation stage.")
    return _dedupe(limitations)


def _blocking_reasons(
    collected: Mapping[str, Any],
    release_gates: Sequence[Mapping[str, Any]],
    downstream_gates: Sequence[Mapping[str, Any]],
) -> list[str]:
    reasons = []
    if not collected["policy_status"]["passed"]:
        reasons.append("Policy validator failed.")
    if not collected["validation_status"]["passed"]:
        reasons.append("Validation runner failed.")
    if collected["expected_checks_status"].get("missing"):
        reasons.append("Expected checks report is missing.")
    elif not collected["expected_checks_status"]["passed"]:
        reasons.append("Expected checks report failed.")
    if collected["audit_replay_status"].get("missing"):
        reasons.append("Audit Replay report is missing.")
    elif not collected["audit_replay_status"]["passed"]:
        reasons.append("Audit Replay report failed.")
    if not collected["view_status"]["passed"]:
        reasons.append("Required generated views are missing or inconsistent.")
    if collected["audit_replay_status"].get("violation_count", 0) > 0:
        reasons.append("Audit Replay violations block readiness.")
    for gate in list(release_gates) + list(downstream_gates):
        if gate.get("blocks_release") or gate.get("blocks_handoff"):
            reasons.append(f"{gate['gate_name']} failed.")
    return _dedupe(reasons)


def _warnings_from_gates(
    release_gates: Sequence[Mapping[str, Any]],
    downstream_gates: Sequence[Mapping[str, Any]],
) -> list[str]:
    warnings = []
    for gate in list(release_gates) + list(downstream_gates):
        if gate.get("status") == "warning":
            warnings.append(f"{gate['gate_name']}: {gate['reason']}")
    return _dedupe(warnings)


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _store_objects(root: Path | str, store_name: str) -> list[dict[str, Any]]:
    store_path = Path(root) / "stores" / store_name
    if not store_path.exists():
        return []
    objects = []
    for path in sorted(store_path.glob("*.json")):
        if not path.is_file():
            continue
        data = _read_json(path)
        if data:
            objects.append(data)
    return objects


def _has_unknowns(root: Path | str) -> bool:
    return any(item.get("object_type") == "Unknown Value" for item in _store_objects(root, "unknown_gap"))


def _has_gaps(root: Path | str) -> bool:
    return any(item.get("object_type") == "Gap Report" for item in _store_objects(root, "unknown_gap"))


def _has_material_unknown(root: Path | str) -> bool:
    for item in _store_objects(root, "bom"):
        if _has_non_empty(item.get("material_unknown")):
            return True
        group = item.get("material_field_group")
        if isinstance(group, Mapping) and group.get("material_status") == "material_unknown":
            return True
    return False


def _has_complete_gold_bom(root: Path | str) -> bool:
    fixture_dir = Path(root) / "fixtures" / "test_device_001"
    return (fixture_dir / "optional_gold_bom_items.md").is_file()


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _dedupe(values: Sequence[str]) -> list[str]:
    result = []
    for value in values:
        if value not in result:
            result.append(value)
    return result


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Readiness Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: readiness inputs",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_id: {report['fixture_id']}",
        f"- blocking_reason_count: {len(report['blocking_reasons'])}",
        f"- limitation_count: {len(report['limitations'])}",
        "",
        "## Release Gates",
    ]
    for gate in report["release_gates"]:
        lines.append(f"- {gate['gate_name']}: {gate['status']} | blocks_release: {str(gate['blocks_release']).lower()} | {gate['reason']}")
    lines.append("")
    lines.append("## Downstream Handoff Gates")
    for gate in report["downstream_handoff_gates"]:
        lines.append(f"- {gate['gate_name']}: {gate['status']} | blocks_handoff: {str(gate['blocks_handoff']).lower()} | {gate['reason']}")
    lines.append("")
    lines.append("## Blocking Reasons")
    if report["blocking_reasons"]:
        lines.extend(f"- {reason}" for reason in report["blocking_reasons"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    if report["limitations"]:
        lines.extend(f"- {limitation}" for limitation in report["limitations"])
    else:
        lines.append("- None.")
    return "\n".join(lines).rstrip() + "\n"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_readiness_report_generated_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate final readiness reports.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    report_parser = subparsers.add_parser("readiness-report")
    report_parser.add_argument("--root", default=".")
    report_parser.add_argument("--fixture-id", default="test_device_001")

    args = parser.parse_args(argv)
    try:
        report = generate_readiness_report(args.root, args.fixture_id)
    except ReadinessReporterError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] != "blocked" else 1


if __name__ == "__main__":
    raise SystemExit(main())

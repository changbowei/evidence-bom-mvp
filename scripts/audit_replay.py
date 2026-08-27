"""Audit Replay reports for Evidence BOM formation history."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event, validate_audit_event
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators


REPLAY_REPORT_JSON = "audit_replay_report.json"
REPLAY_REPORT_MD = "audit_replay_report.md"
REQUIRED_AUDIT_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "audited_object",
    "audited_object_type",
    "event",
    "prior_state",
    "resulting_state",
    "trigger",
    "reason",
    "ordering_information",
)
NON_AUDIT_STORES = (
    "source",
    "evidence",
    "claim",
    "bom",
    "conflict",
    "unknown_gap",
    "review",
    "lifecycle",
)
MATERIAL_KNOWN_FIELDS = (
    "material_category",
    "material_name",
    "material_grade",
    "material_composition",
    "coating_surface_finish",
)
MATERIAL_SUPPORT_FIELDS = (
    "material_claim",
    "material_claims",
    "material_evidence",
    "material_review",
    "human_review",
    "review_decisions",
)
REVIEW_SUPPORT_FIELDS = (
    "human_review",
    "human_review_decision",
    "human_review_decisions",
    "review_decisions",
)


class AuditReplayError(ValueError):
    """Raised when audit replay cannot produce a report."""


def replay_audit(root: Path | str) -> dict[str, Any]:
    """Run Audit Replay and write replay reports."""
    events = load_audit_events(root)
    sequence_report = validate_audit_sequence(root, events)
    history = reconstruct_object_history(root, events)
    consistency_report = check_replay_consistency(root, events)

    violations = sequence_report["violations"] + consistency_report["violations"]
    warnings = sequence_report["warnings"] + consistency_report["warnings"]
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "audit_event_count": len(events),
        "reconstructed_object_count": len(history["objects"]),
        "replay_steps": history["replay_steps"],
        "violations": violations,
        "warnings": warnings,
        "limitations": [
            "Replay reconstructs event order and object transitions from audit records.",
            "Replay reports are not readiness decisions.",
            "Replay does not modify knowledge objects.",
        ],
        "policy_validator_passed": consistency_report["policy_validator_passed"],
        "validation_runner_passed": consistency_report["validation_runner_passed"],
    }
    return write_audit_replay_report(root, report)


def load_audit_events(root: Path | str) -> list[dict[str, Any]]:
    """Load raw Audit Events in deterministic replay order."""
    root_path = Path(root)
    audit_dir = root_path / "stores" / "audit"
    if not audit_dir.exists():
        return []

    events = []
    for path in sorted(audit_dir.glob("*.json")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                data = {"_malformed": "audit event JSON must be an object"}
        except json.JSONDecodeError as error:
            data = {"_malformed": str(error)}
        data["_path"] = path.relative_to(root_path).as_posix()
        events.append(data)
    return sorted(events, key=_event_sort_key)


def validate_audit_sequence(root: Path | str, audit_events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Validate Audit Event shape, identity, and deterministic ordering fields."""
    violations = []
    warnings = []
    seen_ids: dict[str, str] = {}

    for event in audit_events:
        path = str(event.get("_path", ""))
        if "_malformed" in event:
            violations.append(_violation("audit_event_malformed", path=path, message=str(event["_malformed"])))
            continue

        for field in REQUIRED_AUDIT_FIELDS:
            if field not in event:
                violations.append(
                    _violation(
                        "audit_event_missing_field",
                        object_id=event.get("object_id"),
                        object_type=event.get("object_type"),
                        path=path,
                        message=f"Audit Event is missing {field}.",
                    )
                )

        if event.get("object_type") != "Audit Event":
            violations.append(
                _violation(
                    "audit_event_wrong_type",
                    object_id=event.get("object_id"),
                    object_type=event.get("object_type"),
                    path=path,
                    message="Audit object_type must be Audit Event.",
                )
            )

        object_id = event.get("object_id")
        if isinstance(object_id, str):
            if object_id in seen_ids:
                violations.append(
                    _violation(
                        "audit_event_duplicate_id",
                        object_id=object_id,
                        object_type=event.get("object_type"),
                        path=path,
                        message=f"Duplicate Audit Event object_id also appears in {seen_ids[object_id]}.",
                    )
                )
            else:
                seen_ids[object_id] = path

        if "ordering_information" in event and not _ordering_is_sortable(event.get("ordering_information")):
            violations.append(
                _violation(
                    "audit_event_unsortable_ordering",
                    object_id=event.get("object_id"),
                    object_type=event.get("object_type"),
                    path=path,
                    message="Audit Event ordering_information must be numeric or string.",
                )
            )

        if isinstance(object_id, str) and path:
            expected_name = f"{object_id}.json"
            if not path.endswith(expected_name):
                warnings.append(
                    {
                        "rule": "audit_event_filename_mismatch",
                        "object_id": object_id,
                        "object_type": event.get("object_type"),
                        "path": path,
                        "message": "Audit filename does not match object_id.",
                    }
                )

        if _has_required_audit_shape(event):
            try:
                validate_audit_event(_strip_internal(event), root=root)
            except AuditRecorderError as error:
                violations.append(
                    _violation(
                        "audit_event_invalid",
                        object_id=event.get("object_id"),
                        object_type=event.get("object_type"),
                        path=path,
                        message=str(error),
                    )
                )

    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }


def reconstruct_object_history(
    root: Path | str,
    audit_events: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Build lightweight object transition history from Audit Events."""
    objects: dict[str, list[dict[str, Any]]] = {}
    steps = []
    for index, event in enumerate(audit_events, start=1):
        if not _has_required_audit_shape(event):
            continue
        audited_object = str(event.get("audited_object", ""))
        object_type = str(event.get("audited_object_type", ""))
        prior_state = event.get("prior_state")
        resulting_state = event.get("resulting_state")
        step = {
            "step": index,
            "audit_id": event.get("object_id"),
            "ordering_information": event.get("ordering_information"),
            "audited_object": audited_object,
            "audited_object_type": object_type,
            "event": event.get("event"),
            "prior_status": _status_from_state(prior_state),
            "resulting_status": _status_from_state(resulting_state),
            "trigger": event.get("trigger"),
        }
        steps.append(step)
        objects.setdefault(f"{object_type}:{audited_object}", []).append(step)
    return {
        "objects": objects,
        "replay_steps": steps,
    }


def check_replay_consistency(root: Path | str, audit_events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Check current stores against replay-critical consistency rules."""
    violations = []
    warnings = []
    root_path = Path(root)
    claims = _objects_by_id(root_path, "claim")

    violations.extend(_check_claims(root_path))
    violations.extend(_check_bom_items(root_path, claims))
    violations.extend(_check_unknown_gap(root_path))
    violations.extend(_check_conflicts(root_path))
    violations.extend(_check_reviews(root_path))
    violations.extend(_check_lifecycle(root_path))

    policy_report = _policy_report(root_path)
    if not policy_report.get("passed"):
        for item in policy_report.get("violations", []):
            violations.append(
                _violation(
                    "policy_validator",
                    path=item.get("path"),
                    message=f"Policy validator found a forbidden pattern at line {item.get('line_number')}.",
                )
            )

    validation_report = run_validators(root_path)
    if not validation_report.get("passed"):
        for rule_report in validation_report.get("rule_reports", []):
            if not rule_report.get("passed"):
                violations.append(
                    _violation(
                        "validation_runner",
                        message=f"Validation runner failed rule {rule_report.get('rule_name')}.",
                    )
                )

    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
        "policy_validator_passed": bool(policy_report.get("passed")),
        "validation_runner_passed": bool(validation_report.get("passed")),
    }


def write_audit_replay_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Audit Replay reports and append a compact replay Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)

    report_data = dict(report)
    json_path = views_dir / REPLAY_REPORT_JSON
    md_path = views_dir / REPLAY_REPORT_MD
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
                "audited_object": "audit_replay_report",
                "audited_object_type": "Audit Replay Report",
                "event": "audit_replay_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "audit_event_count": report_data["audit_event_count"],
                    "reconstructed_object_count": report_data["reconstructed_object_count"],
                    "violation_count": len(report_data["violations"]),
                    "reports": [
                        f"views/{REPLAY_REPORT_JSON}",
                        f"views/{REPLAY_REPORT_MD}",
                    ],
                },
                "trigger": "audit_replay",
                "reason": "Audit Replay report generated from Audit Events and current stores.",
                "ordering_information": ordering,
                "component": "audit_replay",
            },
        )
    except AuditRecorderError as error:
        raise AuditReplayError(str(error)) from error

    return report_data


def _check_claims(root: Path) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "claim"):
        if data.get("object_type") != "Claim":
            continue
        if not (_has_non_empty(data.get("supporting_evidence")) or _has_non_empty(data.get("inference_justification"))):
            violations.append(
                _violation(
                    "claim_missing_support",
                    object_id=data.get("object_id"),
                    object_type=data.get("object_type"),
                    path=path,
                    message="Claim object has no supporting Evidence or inference justification.",
                )
            )
    return violations


def _check_bom_items(root: Path, claims: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        if not _has_non_empty(data.get("supporting_claims")):
            violations.append(
                _violation(
                    "bom_item_missing_supporting_claims",
                    object_id=data.get("object_id"),
                    object_type=data.get("object_type"),
                    path=path,
                    message="BOM Item has no supporting Claims.",
                )
            )
        if str(data.get("status", "")).lower() == "confirmed":
            if not (_has_evidence_supported_claim(data.get("supporting_claims"), claims) or _has_any_review_ref(data)):
                violations.append(
                    _violation(
                        "confirmed_bom_item_missing_support_or_review",
                        object_id=data.get("object_id"),
                        object_type=data.get("object_type"),
                        path=path,
                        message="Confirmed BOM Item has no Evidence-supported Claim or review reference.",
                    )
                )

        group = data.get("material_field_group")
        if isinstance(group, Mapping) and _material_group_has_known_value(group):
            if not _has_material_support(data, group):
                violations.append(
                    _violation(
                        "material_known_without_support",
                        object_id=data.get("object_id"),
                        object_type=data.get("object_type"),
                        path=path,
                        message="Known material fields have no Claim, Evidence, or Review support.",
                    )
                )
    return violations


def _check_unknown_gap(root: Path) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "unknown_gap"):
        if data.get("object_type") == "Unknown Value":
            for field in ("unknown_reason", "unknown_target", "affected_field_or_relation"):
                if not _has_non_empty(data.get(field)):
                    violations.append(
                        _violation(
                            "unknown_value_missing_required_field",
                            object_id=data.get("object_id"),
                            object_type=data.get("object_type"),
                            path=path,
                            message=f"Unknown Value is missing {field}.",
                        )
                    )
        elif data.get("object_type") == "Gap Report":
            for field in ("gap_target", "missingness_description", "impact"):
                if not _has_non_empty(data.get(field)):
                    violations.append(
                        _violation(
                            "gap_report_missing_required_field",
                            object_id=data.get("object_id"),
                            object_type=data.get("object_type"),
                            path=path,
                            message=f"Gap Report is missing {field}.",
                        )
                    )
    return violations


def _check_conflicts(root: Path) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "conflict"):
        if data.get("object_type") != "Conflict":
            continue
        if not _has_non_empty(data.get("conflicting_claims")):
            violations.append(
                _violation(
                    "conflict_missing_conflicting_claims",
                    object_id=data.get("object_id"),
                    object_type=data.get("object_type"),
                    path=path,
                    message="Conflict object is missing conflicting_claims.",
                )
            )
    return violations


def _check_reviews(root: Path) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "review"):
        if data.get("object_type") != "Human Review Decision":
            continue
        for field in ("review_target", "reason", "evidence_considered", "state_effect", "audit_requirement"):
            if field not in data or not _has_non_empty(data.get(field)):
                violations.append(
                    _violation(
                        "review_missing_required_field",
                        object_id=data.get("object_id"),
                        object_type=data.get("object_type"),
                        path=path,
                        message=f"Review object is missing {field}.",
                    )
                )
    return violations


def _check_lifecycle(root: Path) -> list[dict[str, Any]]:
    violations = []
    for path, data in _load_store_objects(root, "lifecycle"):
        if data.get("object_type") != "Candidate Lifecycle":
            continue
        for field in ("previous_state", "resulting_state", "transition_reason"):
            if not _has_non_empty(data.get(field)):
                violations.append(
                    _violation(
                        "lifecycle_missing_transition_field",
                        object_id=data.get("object_id"),
                        object_type=data.get("object_type"),
                        path=path,
                        message=f"Candidate Lifecycle is missing {field}.",
                    )
                )
    return violations


def _load_store_objects(root: Path, store_name: str) -> list[tuple[str, dict[str, Any]]]:
    store_path = root / "stores" / store_name
    if not store_path.exists():
        return []
    objects = []
    for path in sorted(store_path.glob("*.json")):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        objects.append((path.relative_to(root).as_posix(), data))
    return objects


def _objects_by_id(root: Path, store_name: str) -> dict[str, dict[str, Any]]:
    objects = {}
    for _path, data in _load_store_objects(root, store_name):
        object_id = data.get("object_id")
        if isinstance(object_id, str):
            objects[object_id] = data
    return objects


def _has_evidence_supported_claim(value: Any, claims: Mapping[str, Mapping[str, Any]]) -> bool:
    for claim_id in _reference_ids(value):
        claim = claims.get(claim_id)
        if claim and _has_non_empty(claim.get("supporting_evidence")):
            return True
    return False


def _reference_ids(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    ids = []
    for item in value:
        if isinstance(item, str):
            ids.append(item)
        elif isinstance(item, Mapping):
            for key in ("object_id", "claim_id", "id"):
                if isinstance(item.get(key), str):
                    ids.append(str(item[key]))
                    break
    return ids


def _material_group_has_known_value(material_group: Mapping[str, Any]) -> bool:
    for field in MATERIAL_KNOWN_FIELDS:
        if _is_known_material_value(material_group.get(field)):
            return True
    return False


def _is_known_material_value(value: Any) -> bool:
    if not _has_non_empty(value):
        return False
    if isinstance(value, str) and value.strip().lower() in {"unknown", "not known", "not found"}:
        return False
    if isinstance(value, Mapping):
        status = value.get("status")
        if isinstance(status, str) and status.strip().lower() == "unknown":
            return False
        if value.get("unknown") is True:
            return False
    return True


def _has_material_support(data: Mapping[str, Any], material_group: Mapping[str, Any]) -> bool:
    for field in MATERIAL_SUPPORT_FIELDS:
        if _has_non_empty(data.get(field)) or _has_non_empty(material_group.get(field)):
            return True
    return False


def _has_any_review_ref(data: Mapping[str, Any]) -> bool:
    return any(_has_non_empty(data.get(field)) for field in REVIEW_SUPPORT_FIELDS)


def _policy_report(root: Path) -> dict[str, Any]:
    policy_path = root / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    return scan_forbidden_patterns(root, policy_path=policy_path)


def _event_sort_key(event: Mapping[str, Any]) -> tuple[int, float | str, str]:
    ordering = event.get("ordering_information")
    audit_id = str(event.get("object_id", event.get("_path", "")))
    if isinstance(ordering, bool):
        return (1, str(ordering), audit_id)
    if isinstance(ordering, (int, float)):
        return (0, float(ordering), audit_id)
    if isinstance(ordering, str):
        return (1, ordering, audit_id)
    return (2, repr(ordering), audit_id)


def _ordering_is_sortable(value: Any) -> bool:
    return isinstance(value, (int, float, str)) and not isinstance(value, bool)


def _has_required_audit_shape(event: Mapping[str, Any]) -> bool:
    return all(field in event for field in REQUIRED_AUDIT_FIELDS)


def _strip_internal(event: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in event.items() if not key.startswith("_")}


def _status_from_state(state: Any) -> Any:
    if isinstance(state, Mapping):
        return state.get("status")
    return None


def _violation(
    rule: str,
    object_id: Any = None,
    object_type: Any = None,
    path: Any = None,
    message: str = "",
) -> dict[str, Any]:
    return {
        "rule": rule,
        "object_id": object_id,
        "object_type": object_type,
        "path": path,
        "message": message,
        "blocks_readiness": True,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Audit Replay Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: audit and stores",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- audit_event_count: {report['audit_event_count']}",
        f"- reconstructed_object_count: {report['reconstructed_object_count']}",
        f"- replay_step_count: {len(report['replay_steps'])}",
        f"- violation_count: {len(report['violations'])}",
        f"- policy_validator_passed: {str(report['policy_validator_passed']).lower()}",
        f"- validation_runner_passed: {str(report['validation_runner_passed']).lower()}",
        "",
        "## Replay Steps",
    ]
    if report["replay_steps"]:
        for step in report["replay_steps"]:
            lines.append(
                "- "
                f"{step['step']}: {step['event']} for {step['audited_object_type']} "
                f"{step['audited_object']} ({step['prior_status']} -> {step['resulting_status']})"
            )
    else:
        lines.append("- No audit events.")
    lines.append("")
    lines.append("## Violations")
    if report["violations"]:
        for violation in report["violations"]:
            lines.append(
                "- "
                f"{violation['rule']} | {violation.get('object_type')} | "
                f"{violation.get('object_id')} | {violation['message']}"
            )
    else:
        lines.append("- No violations.")
    lines.append("")
    lines.append("## Limitations")
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    return "\n".join(lines).rstrip() + "\n"


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_replay_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Replay Audit Events into a formation-history report.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    replay_parser = subparsers.add_parser("replay-audit")
    replay_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        report = replay_audit(args.root)
    except AuditReplayError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

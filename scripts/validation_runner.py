"""Deterministic validation runner for Evidence BOM guardrails."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping

from scripts.audit_recorder import AuditRecorderError, validate_audit_event
from scripts.policy_validator import scan_forbidden_patterns


CRITICAL = "critical"
HIGH = "high"
BLOCKS_RELEASE = True

DIRECT_EVIDENCE_SHORTCUT_FIELDS = (
    "evidence",
    "evidence_refs",
    "supporting_evidence",
    "source_evidence",
    "raw_evidence",
)

REVIEW_REFERENCE_FIELDS = (
    "human_review",
    "human_review_decision",
    "review_decisions",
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

UNKNOWN_BOM_FIELDS = (
    "material_unknown",
    "material_unknown_value",
    "unknown_value",
    "unknown_reason",
)

GLOBAL_SCORE_KEYS = (
    "reliability" + "_score",
    "truth" + "_score",
    "proof" + "_score",
    "global" + "_confidence" + "_only",
)

BOM_VIEW_FORBIDDEN_PHRASES = (
    "source_of_truth: true",
    "editable BOM truth",
    "manual BOM table as source of truth",
)

VALIDATORS: tuple[Callable[[Path | str], dict[str, Any]], ...] = (
    lambda root: validate_no_claim_without_evidence(root),
    lambda root: validate_no_evidence_direct_to_bom_item(root),
    lambda root: validate_no_bom_item_without_supporting_claim(root),
    lambda root: validate_no_confirmed_item_without_evidence_or_review(root),
    lambda root: validate_material_field_group_required(root),
    lambda root: validate_unknown_values_not_empty(root),
    lambda root: validate_material_known_has_support(root),
    lambda root: validate_no_global_scores(root),
    lambda root: validate_conflicts_preserve_claims(root),
    lambda root: validate_audit_events_valid(root),
    lambda root: validate_bom_table_generated_view_only(root),
    lambda root: validate_forbidden_patterns(root),
)


def run_validators(root: Path | str) -> dict[str, Any]:
    """Run all current guardrail validators."""
    rule_reports = [validator(root) for validator in VALIDATORS]
    violation_count = sum(report["violation_count"] for report in rule_reports)
    passed = all(report["passed"] for report in rule_reports)
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "rule_count": len(rule_reports),
        "violation_count": violation_count,
        "rule_reports": rule_reports,
    }


def validate_no_claim_without_evidence(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "claim"):
        if data.get("object_type") != "Claim":
            continue
        if not (_has_non_empty(data.get("supporting_evidence")) or _has_non_empty(data.get("inference_justification"))):
            violations.append(
                _violation(
                    path,
                    data,
                    "Claim must include supporting evidence or inference justification.",
                    "Add supporting_evidence links or an inference_justification before validation can pass.",
                )
            )
    return _rule_report("no_claim_without_evidence", violations)


def validate_no_evidence_direct_to_bom_item(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        shortcut_fields = [
            field
            for field in DIRECT_EVIDENCE_SHORTCUT_FIELDS
            if field in data and _has_non_empty(data.get(field))
        ]
        if shortcut_fields:
            violations.append(
                _violation(
                    path,
                    data,
                    "BOM Item contains direct Evidence shortcut fields.",
                    "Move support through supporting_claims; Claims carry Evidence support.",
                    shortcut_fields=shortcut_fields,
                )
            )
    return _rule_report("no_evidence_direct_to_bom_item", violations)


def validate_no_bom_item_without_supporting_claim(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        if not _has_non_empty(data.get("supporting_claims")):
            violations.append(
                _violation(
                    path,
                    data,
                    "BOM Item must include non-empty supporting_claims.",
                    "Add supporting_claims that reference Claim objects before treating this as BOM knowledge.",
                )
            )
    return _rule_report("no_bom_item_without_supporting_claim", violations)


def validate_no_confirmed_item_without_evidence_or_review(root: Path | str) -> dict[str, Any]:
    violations = []
    root_path = Path(root)
    claims_by_id = _objects_by_id(root_path, "claim")
    for path, data in _load_store_objects(root_path, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        if str(data.get("status", "")).lower() != "confirmed":
            continue
        if any(_has_non_empty(data.get(field)) for field in REVIEW_REFERENCE_FIELDS):
            continue
        if _has_evidence_supported_claim(data.get("supporting_claims"), claims_by_id):
            continue
        violations.append(
            _violation(
                path,
                data,
                "Confirmed BOM Item must have Evidence-supported Claims or a Human Review reference.",
                "Add supported Claim references or a structured review reference before confirming the item.",
            )
        )
    return _rule_report("no_confirmed_item_without_evidence_or_review", violations)


def validate_material_field_group_required(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        if not any(
            key in data and _has_non_empty(data.get(key))
            for key in ("material_field_group", "material_unknown", "material_unknown_value")
        ):
            violations.append(
                _violation(
                    path,
                    data,
                    "BOM Item must include material data or an explicit material Unknown Value.",
                    "Add material_field_group, material_unknown, or material_unknown_value.",
                )
            )
    return _rule_report("material_field_group_required", violations)


def validate_unknown_values_not_empty(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "unknown_gap"):
        if data.get("object_type") != "Unknown Value":
            continue
        for field in ("unknown_reason", "unknown_target"):
            if not _has_non_empty(data.get(field)):
                violations.append(
                    _violation(
                        path,
                        data,
                        f"Unknown Value must include non-empty {field}.",
                        f"Add a typed {field} before validation can pass.",
                        field=field,
                    )
                )
        for field in ("affected_field", "relation"):
            if field in data and not _has_non_empty(data.get(field)):
                violations.append(
                    _violation(
                        path,
                        data,
                        f"Unknown Value context field {field} cannot be blank.",
                        "Remove the blank field or provide explicit context.",
                        field=field,
                    )
                )

    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        for field in UNKNOWN_BOM_FIELDS:
            if _is_unknown_value_blank(data.get(field)):
                violations.append(
                    _violation(
                        path,
                        data,
                        f"BOM Item unknown field {field} cannot be blank.",
                        "Replace blank unknown data with an explicit Unknown Value and reason.",
                        field=field,
                    )
                )
    return _rule_report("no_" "blank" "_unknown", violations)


def validate_material_known_has_support(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "bom"):
        if data.get("object_type") != "BOM Item":
            continue
        material_group = data.get("material_field_group")
        if not isinstance(material_group, Mapping):
            continue
        if not _material_group_has_known_value(material_group):
            continue
        if _has_material_support(data, material_group):
            continue
        violations.append(
            _violation(
                path,
                data,
                "Known material fields must have Claim, Evidence, or Review support.",
                "Add material support references or represent material as explicit Unknown.",
            )
        )
    return _rule_report("no_material_known_without_support", violations)


def validate_no_global_scores(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_json_objects_under(root, "stores"):
        for matched_key in _find_keys(data, set(GLOBAL_SCORE_KEYS)):
            violations.append(
                _json_key_violation(
                    path,
                    data,
                    matched_key,
                    "Global score fields are not allowed in stores.",
                    "Use separate Confidence, Evidence Strength, or Source Authority concepts.",
                )
            )
    for path, data in _load_json_objects_under(root, "views"):
        for matched_key in _find_keys(data, set(GLOBAL_SCORE_KEYS)):
            violations.append(
                _json_key_violation(
                    path,
                    data,
                    matched_key,
                    "Global score fields are not allowed in generated views.",
                    "Use separate Confidence, Evidence Strength, or Source Authority concepts.",
                )
            )
    return _rule_report("no_global_" "reliability" "_score", violations, severity=HIGH)


def validate_conflicts_preserve_claims(root: Path | str) -> dict[str, Any]:
    violations = []
    for path, data in _load_store_objects(root, "conflict"):
        if data.get("object_type") != "Conflict":
            continue
        if not _has_non_empty(data.get("conflicting_claims")):
            violations.append(
                _violation(
                    path,
                    data,
                    "Conflict must preserve all Conflicting Claims.",
                    "Add non-empty conflicting_claims links.",
                    field="conflicting_claims",
                )
            )
        if _has_non_empty(data.get("preferred_claim")) and not _has_non_empty(data.get("resolution_rationale")):
            violations.append(
                _violation(
                    path,
                    data,
                    "Preferred Claim requires Resolution Rationale.",
                    "Add resolution_rationale or remove preferred_claim until resolved.",
                    field="resolution_rationale",
                )
            )
        if _has_non_empty(data.get("deleted_claims")):
            violations.append(
                _violation(
                    path,
                    data,
                    "Conflict must not delete non-preferred Claims.",
                    "Restore deleted_claims as preserved Conflicting Claims.",
                    field="deleted_claims",
                )
            )
        for field in ("deleted_conflicting_claims", "non_preferred_claims_deleted"):
            if data.get(field) is True:
                violations.append(
                    _violation(
                        path,
                        data,
                        "Conflict indicates Conflicting Claims were deleted.",
                        "Preserve all Conflicting Claims and remove deletion flags.",
                        field=field,
                    )
                )
    return _rule_report("no_deleted_conflicting_claims", violations)


def validate_audit_events_valid(root: Path | str) -> dict[str, Any]:
    violations = []
    seen_ids: dict[str, Path] = {}
    for path, data in _load_store_objects(root, "audit"):
        object_id = data.get("object_id")
        if isinstance(object_id, str):
            if object_id in seen_ids:
                violations.append(
                    _violation(
                        path,
                        data,
                        "Duplicate Audit Event object_id found across audit files.",
                        "Create a unique Audit Event object_id for each append-only event.",
                        duplicate_of=seen_ids[object_id].as_posix(),
                    )
                )
            else:
                seen_ids[object_id] = path
        try:
            validate_audit_event(data, root=root)
        except AuditRecorderError as error:
            violations.append(
                _violation(
                    path,
                    data,
                    f"Invalid Audit Event: {error}",
                    "Repair the Audit Event fields or append a valid replacement event.",
                )
            )
    return _rule_report("no_audit_overwrite_or_invalid_event", violations)


def validate_bom_table_generated_view_only(root: Path | str) -> dict[str, Any]:
    violations = []
    root_path = Path(root)

    views_path = root_path / "views"
    if views_path.exists():
        for path in sorted(views_path.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            lower_text = text.lower()
            for phrase in BOM_VIEW_FORBIDDEN_PHRASES:
                if phrase.lower() in lower_text:
                    violations.append(
                        {
                            "path": path.relative_to(root_path).as_posix(),
                            "object_id": None,
                            "object_type": None,
                            "message": "Generated view claims BOM truth authority.",
                            "suggested_repair": "Mark the view as generated output and source_of_truth: false.",
                            "matched_phrase": phrase,
                        }
                    )

    for path, data in _load_json_objects_under(root_path, "stores"):
        if path.as_posix().startswith("stores/bom/") and data.get("object_type") == "BOM Table":
            violations.append(
                _violation(
                    path,
                    data,
                    "BOM table object is not allowed in the BOM Knowledge Store.",
                    "Represent BOM knowledge as BOM Item objects; generate tables only under views.",
                )
            )
        text = json.dumps(data, sort_keys=True).lower()
        if "generated bom table source of truth" in text:
            violations.append(
                _violation(
                    path,
                    data,
                    "Store object claims generated BOM table truth authority.",
                    "Remove table truth authority and keep stores as object-based knowledge.",
                )
            )
    return _rule_report("bom_table_generated_view_only", violations)


def validate_forbidden_patterns(root: Path | str) -> dict[str, Any]:
    policy_path = Path(root) / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    policy_report = scan_forbidden_patterns(root, policy_path=policy_path)
    violations = []
    for violation in policy_report["violations"]:
        violations.append(
            {
                "path": violation["path"],
                "message": f"Forbidden policy term matched: {violation['matched_term']}",
                "suggested_repair": "Remove the forbidden field or concept from store/view/output content.",
                "matched_term": violation["matched_term"],
                "line_number": violation["line_number"],
            }
        )
    return _rule_report("forbidden_pattern_policy", violations)


def _rule_report(
    rule_name: str,
    violations: list[dict[str, Any]],
    severity: str = CRITICAL,
) -> dict[str, Any]:
    passed = not violations
    return {
        "rule_name": rule_name,
        "passed": passed,
        "status": "passed" if passed else "failed",
        "severity": severity,
        "blocks_release": BLOCKS_RELEASE,
        "violation_count": len(violations),
        "violations": violations,
    }


def _violation(
    path: Path,
    data: Mapping[str, Any],
    message: str,
    suggested_repair: str,
    **extra: Any,
) -> dict[str, Any]:
    result = {
        "path": path.as_posix(),
        "object_id": data.get("object_id"),
        "object_type": data.get("object_type"),
        "message": message,
        "suggested_repair": suggested_repair,
    }
    result.update(extra)
    return result


def _json_key_violation(
    path: Path,
    data: Mapping[str, Any],
    matched_key: str,
    message: str,
    suggested_repair: str,
) -> dict[str, Any]:
    return {
        "path": path.as_posix(),
        "object_id": data.get("object_id"),
        "object_type": data.get("object_type"),
        "message": message,
        "suggested_repair": suggested_repair,
        "matched_key": matched_key,
    }


def _load_store_objects(root: Path | str, store_name: str) -> list[tuple[Path, dict[str, Any]]]:
    root_path = Path(root)
    store_path = root_path / "stores" / store_name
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
        objects.append((path.relative_to(root_path), data if isinstance(data, dict) else {}))
    return objects


def _load_json_objects_under(root: Path | str, relative_dir: str) -> list[tuple[Path, dict[str, Any]]]:
    root_path = Path(root)
    target_path = root_path / relative_dir
    if not target_path.exists():
        return []

    objects = []
    for path in sorted(target_path.rglob("*.json")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict):
            objects.append((path.relative_to(root_path), data))
    return objects


def _objects_by_id(root: Path, store_name: str) -> dict[str, dict[str, Any]]:
    objects = {}
    for _path, data in _load_store_objects(root, store_name):
        object_id = data.get("object_id")
        if isinstance(object_id, str):
            objects[object_id] = data
    return objects


def _has_evidence_supported_claim(value: Any, claims_by_id: Mapping[str, Mapping[str, Any]]) -> bool:
    for claim_id in _extract_reference_ids(value):
        claim = claims_by_id.get(claim_id)
        if not claim:
            continue
        if _has_non_empty(claim.get("supporting_evidence")) or _has_non_empty(claim.get("inference_justification")):
            return True
    return False


def _extract_reference_ids(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []

    reference_ids = []
    for item in value:
        if isinstance(item, str):
            reference_ids.append(item)
        elif isinstance(item, Mapping):
            for key in ("object_id", "claim_id", "id"):
                candidate = item.get(key)
                if isinstance(candidate, str):
                    reference_ids.append(candidate)
                    break
    return reference_ids


def _find_keys(value: Any, target_keys: set[str]) -> list[str]:
    matches = []
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key in target_keys:
                matches.append(key)
            matches.extend(_find_keys(child, target_keys))
    elif isinstance(value, list):
        for child in value:
            matches.extend(_find_keys(child, target_keys))
    return matches


def _is_unknown_value_blank(value: Any) -> bool:
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, Mapping):
        for field in ("unknown_reason", "reason"):
            if field in value and not _has_non_empty(value.get(field)):
                return True
    return False


def _material_group_has_known_value(material_group: Mapping[str, Any]) -> bool:
    for field in MATERIAL_KNOWN_FIELDS:
        value = material_group.get(field)
        if _is_known_material_value(value):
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


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Evidence BOM guardrail validation.")
    parser.add_argument("--root", default=".", help="Repository root to validate.")
    args = parser.parse_args(argv)

    report = run_validators(args.root)
    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

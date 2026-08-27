"""Unknown Value and Gap Report generation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.material_evaluator import MaterialEvaluatorError, read_bom_item
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


UNKNOWN_GAP_STORE = "unknown_gap"
UNKNOWN_OBJECT_TYPE = "Unknown Value"
GAP_OBJECT_TYPE = "Gap Report"
REQUIRED_UNKNOWN_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "unknown_target",
    "affected_field_or_relation",
    "unknown_reason",
    "related_objects",
    "related_conflict",
    "related_gap",
    "confidence",
    "human_review_decision",
)
REQUIRED_GAP_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "gap_target",
    "gap_type",
    "missingness_description",
    "impact",
    "related_objects",
    "related_unknown",
    "related_conflict",
    "applicability_context",
    "human_review_decision",
)
EMPTY_REASON_PLACEHOLDERS = {"blank", "none", "null", "tbd", "todo", "-", "--"}
DISALLOWED_GAP_MARKER = "gap_filled_by_hallucination"


class UnknownGapError(ValueError):
    """Raised when Unknown Value or Gap Report handling violates conventions."""


def create_unknown_value(
    root: Path | str,
    unknown_id: str,
    unknown_target: str,
    affected_field_or_relation: str,
    unknown_reason: str,
    related_objects: Sequence[Any] | None = None,
    status: str = "open unknown",
    related_conflict: Any = None,
    related_gap: Any = None,
    confidence: Any = None,
    human_review_decision: Any = None,
) -> dict[str, Any]:
    """Create an explicit Unknown Value object."""
    data = {
        "object_type": UNKNOWN_OBJECT_TYPE,
        "object_id": unknown_id,
        "status": status,
        "unknown_target": unknown_target,
        "affected_field_or_relation": affected_field_or_relation,
        "unknown_reason": unknown_reason,
        "related_objects": list(related_objects or []),
        "related_conflict": related_conflict,
        "related_gap": related_gap,
        "confidence": confidence,
        "human_review_decision": human_review_decision,
    }
    validated = validate_unknown_value(root, data)
    _reject_existing(root, unknown_id)
    try:
        created = create_object(root, UNKNOWN_GAP_STORE, unknown_id, validated)
        append_audit_event(
            root,
            _audit_event(
                root,
                unknown_id,
                audited_object_type=UNKNOWN_OBJECT_TYPE,
                event="unknown_value_created",
                resulting_state=created,
                reason=unknown_reason,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise UnknownGapError(str(error)) from error
    return created


def create_gap_report(
    root: Path | str,
    gap_id: str,
    gap_target: str,
    gap_type: str,
    missingness_description: str,
    impact: str,
    related_objects: Sequence[Any] | None = None,
    status: str = "open gap",
    related_unknown: Any = None,
    related_conflict: Any = None,
    applicability_context: str = "unknown",
    human_review_decision: Any = None,
) -> dict[str, Any]:
    """Create a Gap Report object."""
    data = {
        "object_type": GAP_OBJECT_TYPE,
        "object_id": gap_id,
        "status": status,
        "gap_target": gap_target,
        "gap_type": gap_type,
        "missingness_description": missingness_description,
        "impact": impact,
        "related_objects": list(related_objects or []),
        "related_unknown": related_unknown,
        "related_conflict": related_conflict,
        "applicability_context": applicability_context,
        "human_review_decision": human_review_decision,
    }
    validated = validate_gap_report(root, data)
    _reject_existing(root, gap_id)
    try:
        created = create_object(root, UNKNOWN_GAP_STORE, gap_id, validated)
        append_audit_event(
            root,
            _audit_event(
                root,
                gap_id,
                audited_object_type=GAP_OBJECT_TYPE,
                event="gap_report_created",
                resulting_state=created,
                reason=missingness_description,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise UnknownGapError(str(error)) from error
    return created


def generate_material_unknown_gap(
    root: Path | str,
    bom_item_id: str,
    reason: str = "material unknown affects downstream use",
) -> dict[str, dict[str, Any]]:
    """Create linked material Unknown Value and Gap Report objects."""
    try:
        bom_item = read_bom_item(root, bom_item_id)
    except MaterialEvaluatorError as error:
        raise UnknownGapError(str(error)) from error
    if not _bom_has_material_unknown(bom_item):
        raise UnknownGapError("BOM Item does not have material unknown state")

    unknown_id = _next_object_id(root, f"unknown_material_{_safe_filename_part(bom_item_id)}")
    gap_id = _next_object_id(root, f"gap_material_{_safe_filename_part(bom_item_id)}")
    bom_ref = {"object_type": "BOM Item", "object_id": bom_item_id}
    unknown_ref = {"object_type": UNKNOWN_OBJECT_TYPE, "object_id": unknown_id}

    unknown = create_unknown_value(
        root,
        unknown_id,
        unknown_target=bom_item_id,
        affected_field_or_relation="material_field_group",
        unknown_reason=_material_unknown_reason(bom_item),
        related_objects=[bom_ref],
        related_gap=gap_id,
    )
    gap = create_gap_report(
        root,
        gap_id,
        gap_target=bom_item_id,
        gap_type="missing_material",
        missingness_description=reason,
        impact="Blocks downstream analysis until material is resolved.",
        related_objects=[bom_ref, unknown_ref],
        related_unknown=unknown_id,
        applicability_context=bom_item.get("applicability", "unknown"),
    )
    return {"unknown_value": unknown, "gap_report": gap}


def read_unknown_gap_object(root: Path | str, object_id: str) -> dict[str, Any]:
    """Read an Unknown Value or Gap Report object."""
    _validate_object_id(object_id, "object_id")
    try:
        data = read_object(root, UNKNOWN_GAP_STORE, object_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise UnknownGapError(str(error)) from error
    if data.get("object_type") == UNKNOWN_OBJECT_TYPE:
        return validate_unknown_value(root, data)
    if data.get("object_type") == GAP_OBJECT_TYPE:
        return validate_gap_report(root, data)
    raise UnknownGapError("object_type must be Unknown Value or Gap Report")


def list_unknown_values(root: Path | str) -> list[str]:
    """List Unknown Value object ids."""
    return _list_by_type(root, UNKNOWN_OBJECT_TYPE)


def list_gap_reports(root: Path | str) -> list[str]:
    """List Gap Report object ids."""
    return _list_by_type(root, GAP_OBJECT_TYPE)


def validate_unknown_value(root: Path | str, unknown_data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate an Unknown Value object without writing it."""
    if not isinstance(unknown_data, Mapping):
        raise UnknownGapError("Unknown Value must be a mapping")
    missing = [field for field in REQUIRED_UNKNOWN_FIELDS if field not in unknown_data]
    if missing:
        raise UnknownGapError(f"missing Unknown Value field: {missing[0]}")
    if unknown_data["object_type"] != UNKNOWN_OBJECT_TYPE:
        raise UnknownGapError("object_type must be Unknown Value")

    object_id = unknown_data["object_id"]
    _validate_object_id(object_id, "object_id")
    for field in ("unknown_target", "affected_field_or_relation", "unknown_reason", "status"):
        if not _has_text(unknown_data.get(field)):
            raise UnknownGapError(f"{field} is required")
    if _is_empty_reason_placeholder(str(unknown_data["unknown_reason"])):
        raise UnknownGapError("unknown_reason cannot be an empty placeholder")
    if not isinstance(unknown_data.get("related_objects"), list):
        raise UnknownGapError("related_objects must be a list")

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, UNKNOWN_GAP_STORE, object_id, dict(unknown_data))
    except ObjectStoreError as error:
        raise UnknownGapError(str(error)) from error


def validate_gap_report(root: Path | str, gap_data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a Gap Report object without writing it."""
    if not isinstance(gap_data, Mapping):
        raise UnknownGapError("Gap Report must be a mapping")
    missing = [field for field in REQUIRED_GAP_FIELDS if field not in gap_data]
    if missing:
        raise UnknownGapError(f"missing Gap Report field: {missing[0]}")
    if gap_data["object_type"] != GAP_OBJECT_TYPE:
        raise UnknownGapError("object_type must be Gap Report")

    object_id = gap_data["object_id"]
    _validate_object_id(object_id, "object_id")
    for field in ("gap_target", "gap_type", "missingness_description", "impact", "status"):
        if not _has_text(gap_data.get(field)):
            raise UnknownGapError(f"{field} is required")
    if not isinstance(gap_data.get("related_objects"), list):
        raise UnknownGapError("related_objects must be a list")
    if DISALLOWED_GAP_MARKER in json.dumps(gap_data, sort_keys=True):
        raise UnknownGapError("Gap Report cannot claim missingness was filled by unsupported content")

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, UNKNOWN_GAP_STORE, object_id, dict(gap_data))
    except ObjectStoreError as error:
        raise UnknownGapError(str(error)) from error


def _list_by_type(root: Path | str, object_type: str) -> list[str]:
    ids = []
    for object_id in list_objects(root, UNKNOWN_GAP_STORE):
        data = read_unknown_gap_object(root, object_id)
        if data.get("object_type") == object_type:
            ids.append(object_id)
    return ids


def _bom_has_material_unknown(bom_item: Mapping[str, Any]) -> bool:
    if isinstance(bom_item.get("material_unknown"), Mapping):
        return True
    group = bom_item.get("material_field_group")
    return isinstance(group, Mapping) and group.get("material_status") == "material_unknown"


def _material_unknown_reason(bom_item: Mapping[str, Any]) -> str:
    unknown = bom_item.get("material_unknown")
    if isinstance(unknown, Mapping) and _has_text(unknown.get("unknown_reason")):
        return str(unknown["unknown_reason"])
    group = bom_item.get("material_field_group")
    if isinstance(group, Mapping):
        group_unknown = group.get("material_unknown")
        if isinstance(group_unknown, Mapping) and _has_text(group_unknown.get("unknown_reason")):
            return str(group_unknown["unknown_reason"])
    return "unknown"


def _audit_event(
    root: Path | str,
    object_id: str,
    audited_object_type: str,
    event: str,
    resulting_state: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, object_id, event)
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": object_id,
        "audited_object_type": audited_object_type,
        "event": event,
        "prior_state": {"object_id": object_id, "status": "not_created"},
        "resulting_state": resulting_state,
        "trigger": "unknown_gap_generator",
        "reason": reason,
        "ordering_information": ordering,
        "component": "unknown_gap_generator",
    }


def _next_audit_id(root: Path | str, object_id: str, event: str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(object_id)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _next_object_id(root: Path | str, base_id: str) -> str:
    store_dir = Path(root) / "stores" / UNKNOWN_GAP_STORE
    store_dir.mkdir(parents=True, exist_ok=True)
    if not (store_dir / f"{base_id}.json").exists():
        return base_id
    sequence = 2
    while True:
        object_id = f"{base_id}_{sequence:06d}"
        if not (store_dir / f"{object_id}.json").exists():
            return object_id
        sequence += 1


def _reject_existing(root: Path | str, object_id: str) -> None:
    path = Path(root) / "stores" / UNKNOWN_GAP_STORE / f"{object_id}.json"
    if path.exists():
        raise UnknownGapError("unknown/gap object already exists")


def _is_empty_reason_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return normalized in EMPTY_REASON_PLACEHOLDERS or normalized == ("blank" + "_unknown")


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise UnknownGapError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise UnknownGapError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise UnknownGapError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise UnknownGapError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "object"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create Unknown Values and Gap Reports.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    unknown_parser = subparsers.add_parser("create-unknown")
    unknown_parser.add_argument("--root", default=".")
    unknown_parser.add_argument("--unknown-id", required=True)
    unknown_parser.add_argument("--unknown-target", required=True)
    unknown_parser.add_argument("--affected-field", required=True)
    unknown_parser.add_argument("--unknown-reason", required=True)
    unknown_parser.add_argument("--related-object", action="append", dest="related_objects")

    gap_parser = subparsers.add_parser("create-gap")
    gap_parser.add_argument("--root", default=".")
    gap_parser.add_argument("--gap-id", required=True)
    gap_parser.add_argument("--gap-target", required=True)
    gap_parser.add_argument("--gap-type", required=True)
    gap_parser.add_argument("--missingness-description", required=True)
    gap_parser.add_argument("--impact", required=True)
    gap_parser.add_argument("--related-object", action="append", dest="related_objects")

    material_parser = subparsers.add_parser("generate-material-unknown-gap")
    material_parser.add_argument("--root", default=".")
    material_parser.add_argument("--bom-item-id", required=True)
    material_parser.add_argument("--reason", default="material unknown affects downstream use")

    list_unknown_parser = subparsers.add_parser("list-unknowns")
    list_unknown_parser.add_argument("--root", default=".")

    list_gap_parser = subparsers.add_parser("list-gaps")
    list_gap_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "create-unknown":
            result = create_unknown_value(
                args.root,
                args.unknown_id,
                args.unknown_target,
                args.affected_field,
                args.unknown_reason,
                related_objects=args.related_objects,
            )
        elif args.command == "create-gap":
            result = create_gap_report(
                args.root,
                args.gap_id,
                args.gap_target,
                args.gap_type,
                args.missingness_description,
                args.impact,
                related_objects=args.related_objects,
            )
        elif args.command == "generate-material-unknown-gap":
            result = generate_material_unknown_gap(args.root, args.bom_item_id, reason=args.reason)
        elif args.command == "list-unknowns":
            result = list_unknown_values(args.root)
        else:
            result = list_gap_reports(args.root)
    except UnknownGapError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

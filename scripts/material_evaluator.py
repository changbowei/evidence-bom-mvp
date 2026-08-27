"""Material field group handling for BOM Items."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.bom_integrator import BomIntegratorError, validate_bom_item_object
from scripts.claim_creator import ClaimCreatorError, read_claim
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


BOM_STORE = "bom"
BOM_OBJECT_TYPE = "BOM Item"
MATERIAL_FIELDS = (
    "material_category",
    "material_name",
    "material_grade",
    "material_composition",
    "coating_surface_finish",
)
MATERIAL_GROUP_FIELDS = MATERIAL_FIELDS + (
    "material_status",
    "material_confidence",
    "material_applicability",
    "material_claims",
    "material_evidence",
    "material_review",
    "material_unknown",
    "material_conflicts",
    "material_gaps",
)
ALLOWED_MATERIAL_STATUSES = {
    "material_unknown",
    "material_known",
    "material_conflict",
    "material_review_required",
    "material_deferred",
    "not_applicable",
}
MATERIAL_CLAIM_TYPES = {
    "material",
    "material_category",
    "material_name",
    "material_grade",
    "material_composition",
    "coating_surface_finish",
}


class MaterialEvaluatorError(ValueError):
    """Raised when material field group handling violates MVP conventions."""


def initialize_material_unknown(
    root: Path | str,
    bom_item_id: str,
    unknown_reason: str = "not found",
) -> dict[str, Any]:
    """Initialize a BOM Item with explicit unknown material state."""
    prior = read_bom_item(root, bom_item_id)
    updated = dict(prior)
    unknown = _material_unknown(unknown_reason, list(MATERIAL_FIELDS))
    updated["material_unknown"] = unknown
    updated["material_field_group"] = _unknown_material_group(unknown)
    return _write_material_update(
        root,
        bom_item_id,
        prior,
        updated,
        event="material_unknown_initialized",
        reason=unknown_reason,
    )


def set_material_from_claim(
    root: Path | str,
    bom_item_id: str,
    material_claim_ids: Sequence[str] | str | None,
    material_fields: Mapping[str, Any],
    reason: str,
) -> dict[str, Any]:
    """Set known material fields only when supported by material Claims or review."""
    if not _has_text(reason):
        raise MaterialEvaluatorError("material update reason is required")
    if not isinstance(material_fields, Mapping):
        raise MaterialEvaluatorError("material_fields must be a mapping")
    _validate_material_field_keys(material_fields)

    prior = read_bom_item(root, bom_item_id)
    review_refs = _normalize_review_refs(material_fields.get("material_review"))
    claim_ids = _normalize_ids(material_claim_ids)
    claims = [_read_material_claim(root, claim_id) for claim_id in claim_ids]
    evidence_ids = _evidence_from_claims(claims)
    known_values = _known_material_values(material_fields)

    if known_values and not (claim_ids or evidence_ids or review_refs):
        raise MaterialEvaluatorError("known material requires Claim, Evidence, or Review support")
    if claims and not evidence_ids and not review_refs:
        raise MaterialEvaluatorError("material Claim requires Evidence unless Review support is provided")
    _validate_specific_support(known_values, claims, review_refs)
    _validate_coating_separation(known_values)

    unknown = _resolved_material_unknown()
    material_group = _base_material_group(
        status="material_known",
        material_claims=claim_ids,
        material_evidence=evidence_ids,
        material_review=review_refs,
        material_unknown=unknown,
    )
    for field in MATERIAL_FIELDS:
        if field in known_values:
            material_group[field] = known_values[field]
        else:
            material_group[field] = _unknown_field("not stated by material support")

    updated = dict(prior)
    updated["material_unknown"] = unknown
    updated["material_field_group"] = material_group
    updated["material_claims"] = claim_ids
    updated["material_evidence"] = evidence_ids
    updated["material_review"] = review_refs
    return _write_material_update(
        root,
        bom_item_id,
        prior,
        updated,
        event="material_field_updated",
        reason=reason,
    )


def set_material_unknown(
    root: Path | str,
    bom_item_id: str,
    unknown_reason: str,
    affected_fields: Sequence[str] | str | None = None,
    reason: str = "",
) -> dict[str, Any]:
    """Set a BOM Item material state to explicit Unknown."""
    prior = read_bom_item(root, bom_item_id)
    fields = _normalize_affected_fields(affected_fields)
    unknown = _material_unknown(unknown_reason, fields)
    updated = dict(prior)
    updated["material_unknown"] = unknown
    updated["material_field_group"] = _unknown_material_group(unknown)
    return _write_material_update(
        root,
        bom_item_id,
        prior,
        updated,
        event="material_unknown_set",
        reason=reason or unknown_reason,
    )


def validate_material_field_group(
    root: Path | str,
    bom_item_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a BOM Item material field group without writing it."""
    if not isinstance(bom_item_data, Mapping):
        raise MaterialEvaluatorError("BOM Item must be a mapping")
    if bom_item_data.get("object_type") != BOM_OBJECT_TYPE:
        raise MaterialEvaluatorError("object_type must be BOM Item")

    group = bom_item_data.get("material_field_group")
    if not isinstance(group, Mapping):
        raise MaterialEvaluatorError("material_field_group is required")
    missing = [field for field in MATERIAL_GROUP_FIELDS if field not in group]
    if missing:
        raise MaterialEvaluatorError(f"missing material field group field: {missing[0]}")

    status = group.get("material_status")
    if status not in ALLOWED_MATERIAL_STATUSES:
        raise MaterialEvaluatorError("invalid material status")

    unknown = group.get("material_unknown")
    if status == "material_unknown":
        _validate_unknown(unknown)
    elif status == "material_known":
        known_values = _known_material_values(group)
        if not known_values:
            raise MaterialEvaluatorError("known material requires known material fields")
        claim_ids = _normalize_ids(group.get("material_claims"))
        review_refs = _normalize_review_refs(group.get("material_review"))
        claims = [_read_material_claim(root, claim_id) for claim_id in claim_ids]
        evidence_ids = _normalize_ids(group.get("material_evidence"))
        if not (claim_ids or evidence_ids or review_refs):
            raise MaterialEvaluatorError("known material requires support")
        if claims and not (_evidence_from_claims(claims) or review_refs):
            raise MaterialEvaluatorError("material Claim requires Evidence unless Review support is provided")
        _validate_specific_support(known_values, claims, review_refs)
        _validate_coating_separation(known_values)

    try:
        validate_bom_item_object(root, bom_item_data)
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, BOM_STORE, bom_item_data["object_id"], dict(bom_item_data))
    except (BomIntegratorError, ObjectStoreError) as error:
        raise MaterialEvaluatorError(str(error)) from error


def read_bom_item(root: Path | str, bom_item_id: str) -> dict[str, Any]:
    """Read a BOM Item object for material evaluation."""
    _validate_object_id(bom_item_id, "bom_item_id")
    try:
        return read_object(root, BOM_STORE, bom_item_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise MaterialEvaluatorError(str(error)) from error


def list_material_states(root: Path | str) -> list[dict[str, Any]]:
    """List material states for BOM Items."""
    states = []
    for bom_item_id in list_objects(root, BOM_STORE):
        item = read_bom_item(root, bom_item_id)
        group = item.get("material_field_group", {})
        states.append(
            {
                "bom_item_id": bom_item_id,
                "status": item.get("status"),
                "material_status": group.get("material_status"),
                "material_field_group": group,
            }
        )
    return states


def _write_material_update(
    root: Path | str,
    bom_item_id: str,
    prior: Mapping[str, Any],
    updated: Mapping[str, Any],
    event: str,
    reason: str,
) -> dict[str, Any]:
    result = validate_material_field_group(root, updated)
    try:
        created = create_object(root, BOM_STORE, bom_item_id, result)
        append_audit_event(
            root,
            _audit_event(
                root,
                bom_item_id,
                event=event,
                prior_state=dict(prior),
                resulting_state=created,
                reason=reason,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise MaterialEvaluatorError(str(error)) from error
    return created


def _read_material_claim(root: Path | str, claim_id: str) -> dict[str, Any]:
    _validate_object_id(claim_id, "claim_id")
    try:
        claim = read_claim(root, claim_id)
    except ClaimCreatorError as error:
        raise MaterialEvaluatorError("material Claim does not exist") from error
    if claim.get("object_type") != "Claim":
        raise MaterialEvaluatorError("material support must be a Claim")
    if claim.get("status") not in {"qualified", "accepted"}:
        raise MaterialEvaluatorError("material Claim must be qualified or accepted")
    if not (
        _has_non_empty_value(claim.get("supporting_evidence"))
        or _has_non_empty_value(claim.get("inference_justification"))
    ):
        raise MaterialEvaluatorError("material Claim requires support")
    if _claim_material_kind(claim) not in MATERIAL_CLAIM_TYPES:
        raise MaterialEvaluatorError("Claim is not material-related")
    return claim


def _validate_specific_support(
    known_values: Mapping[str, Any],
    claims: Sequence[Mapping[str, Any]],
    review_refs: Sequence[str],
) -> None:
    if review_refs:
        return
    if "material_grade" in known_values and not _has_claim_kind(claims, "material_grade"):
        raise MaterialEvaluatorError("material_grade requires grade-specific support")
    if "material_composition" in known_values and not _has_claim_kind(claims, "material_composition"):
        raise MaterialEvaluatorError("material_composition requires composition-specific support")


def _validate_coating_separation(known_values: Mapping[str, Any]) -> None:
    coating = known_values.get("coating_surface_finish")
    material_name = known_values.get("material_name")
    if _has_text(coating) and _has_text(material_name):
        if str(coating).strip().lower() == str(material_name).strip().lower():
            raise MaterialEvaluatorError("coating_surface_finish must remain separate from material_name")


def _known_material_values(values: Mapping[str, Any]) -> dict[str, Any]:
    known = {}
    for field in MATERIAL_FIELDS:
        if field in values and _is_known_value(values[field]):
            known[field] = values[field]
    return known


def _validate_material_field_keys(values: Mapping[str, Any]) -> None:
    allowed = set(MATERIAL_FIELDS) | {"material_review"}
    unsupported = [key for key in values if key not in allowed]
    if unsupported:
        raise MaterialEvaluatorError("unsupported material update field")


def _is_known_value(value: Any) -> bool:
    if not _has_non_empty_value(value):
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


def _unknown_material_group(unknown: Mapping[str, Any]) -> dict[str, Any]:
    group = _base_material_group(
        status="material_unknown",
        material_claims=[],
        material_evidence=[],
        material_review=[],
        material_unknown=dict(unknown),
    )
    for field in MATERIAL_FIELDS:
        group[field] = _unknown_field(unknown["unknown_reason"])
    return group


def _base_material_group(
    status: str,
    material_claims: list[str],
    material_evidence: list[str],
    material_review: list[str],
    material_unknown: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "material_status": status,
        "material_confidence": None,
        "material_applicability": "unknown",
        "material_claims": material_claims,
        "material_evidence": material_evidence,
        "material_review": material_review,
        "material_unknown": dict(material_unknown),
        "material_conflicts": [],
        "material_gaps": [],
    }


def _unknown_field(reason: str) -> dict[str, str]:
    return {
        "status": "unknown",
        "unknown_reason": reason,
    }


def _material_unknown(reason: str, affected_fields: Sequence[str]) -> dict[str, Any]:
    if not _has_text(reason):
        raise MaterialEvaluatorError("unknown_reason is required")
    fields = list(affected_fields) or list(MATERIAL_FIELDS)
    return {
        "unknown_target": "material field group",
        "unknown_reason": reason,
        "status": "open unknown",
        "affected_fields": fields,
    }


def _resolved_material_unknown() -> dict[str, Any]:
    return {
        "unknown_target": "material field group",
        "unknown_reason": "material known from support",
        "status": "closed unknown",
        "affected_fields": [],
    }


def _validate_unknown(value: Any) -> None:
    if not isinstance(value, Mapping):
        raise MaterialEvaluatorError("material_unknown must be explicit")
    for field in ("unknown_target", "unknown_reason", "status", "affected_fields"):
        if field not in value:
            raise MaterialEvaluatorError(f"material_unknown missing {field}")
    if not _has_text(value.get("unknown_target")):
        raise MaterialEvaluatorError("material_unknown unknown_target is required")
    if not _has_text(value.get("unknown_reason")):
        raise MaterialEvaluatorError("material_unknown unknown_reason is required")
    if not _has_text(value.get("status")):
        raise MaterialEvaluatorError("material_unknown status is required")
    if not isinstance(value.get("affected_fields"), list):
        raise MaterialEvaluatorError("material_unknown affected_fields must be a list")


def _claim_material_kind(claim: Mapping[str, Any]) -> str:
    for field in ("claim_type", "target_field_or_relation"):
        value = claim.get(field)
        if isinstance(value, str) and value.strip() in MATERIAL_CLAIM_TYPES:
            return value.strip()
    return str(claim.get("claim_type", "")).strip()


def _has_claim_kind(claims: Sequence[Mapping[str, Any]], kind: str) -> bool:
    return any(_claim_material_kind(claim) == kind for claim in claims)


def _evidence_from_claims(claims: Sequence[Mapping[str, Any]]) -> list[str]:
    evidence_ids: list[str] = []
    for claim in claims:
        for evidence_id in claim.get("supporting_evidence", []):
            if isinstance(evidence_id, str) and evidence_id not in evidence_ids:
                evidence_ids.append(evidence_id)
    return evidence_ids


def _normalize_ids(value: Sequence[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def _normalize_review_refs(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str) and item.strip()]
    return []


def _normalize_affected_fields(value: Sequence[str] | str | None) -> list[str]:
    fields = _normalize_ids(value)
    if not fields:
        return list(MATERIAL_FIELDS)
    unknown = [field for field in fields if field not in MATERIAL_FIELDS]
    if unknown:
        raise MaterialEvaluatorError("affected_fields contains unsupported material field")
    return fields


def _audit_event(
    root: Path | str,
    bom_item_id: str,
    event: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, bom_item_id, event)
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": bom_item_id,
        "audited_object_type": BOM_OBJECT_TYPE,
        "event": event,
        "prior_state": prior_state,
        "resulting_state": resulting_state,
        "trigger": "material_evaluator",
        "reason": reason,
        "ordering_information": ordering,
        "component": "material_evaluator",
    }


def _next_audit_id(root: Path | str, bom_item_id: str, event: str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(bom_item_id)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise MaterialEvaluatorError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise MaterialEvaluatorError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise MaterialEvaluatorError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise MaterialEvaluatorError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "bom_item"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_non_empty_value(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate BOM Item material fields.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    unknown_parser = subparsers.add_parser("set-material-unknown")
    unknown_parser.add_argument("--root", default=".")
    unknown_parser.add_argument("--bom-item-id", required=True)
    unknown_parser.add_argument("--unknown-reason", required=True)
    unknown_parser.add_argument("--affected-field", action="append", dest="affected_fields")
    unknown_parser.add_argument("--reason", default="")

    claim_parser = subparsers.add_parser("set-material-from-claim")
    claim_parser.add_argument("--root", default=".")
    claim_parser.add_argument("--bom-item-id", required=True)
    claim_parser.add_argument("--material-claim-id", action="append", dest="material_claim_ids")
    claim_parser.add_argument("--material-category")
    claim_parser.add_argument("--material-name")
    claim_parser.add_argument("--material-grade")
    claim_parser.add_argument("--material-composition")
    claim_parser.add_argument("--coating-surface-finish")
    claim_parser.add_argument("--material-review", action="append", dest="material_review")
    claim_parser.add_argument("--reason", required=True)

    list_parser = subparsers.add_parser("list-material-states")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "set-material-unknown":
            result = set_material_unknown(
                args.root,
                args.bom_item_id,
                args.unknown_reason,
                affected_fields=args.affected_fields,
                reason=args.reason,
            )
        elif args.command == "set-material-from-claim":
            material_fields = {
                "material_category": args.material_category,
                "material_name": args.material_name,
                "material_grade": args.material_grade,
                "material_composition": args.material_composition,
                "coating_surface_finish": args.coating_surface_finish,
                "material_review": args.material_review or [],
            }
            result = set_material_from_claim(
                args.root,
                args.bom_item_id,
                args.material_claim_ids,
                material_fields,
                args.reason,
            )
        else:
            result = list_material_states(args.root)
    except MaterialEvaluatorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

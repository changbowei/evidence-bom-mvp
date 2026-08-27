"""BOM Item integration from qualified or accepted Claims."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.claim_creator import ClaimCreatorError, read_claim
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


BOM_STORE = "bom"
LIFECYCLE_STORE = "lifecycle"
BOM_OBJECT_TYPE = "BOM Item"
LIFECYCLE_OBJECT_TYPE = "Candidate Lifecycle"
ALLOWED_CLAIM_STATUSES = {"qualified", "accepted"}
ALLOWED_BOM_STATUSES = {
    "candidate",
    "inferred",
    "confirmed",
    "rejected",
    "deferred",
    "needs_review",
    "merged",
    "split",
}
DIRECT_SUPPORT_FIELDS = (
    "evidence",
    "evidence_refs",
    "supporting_evidence",
    "source_evidence",
    "raw_evidence",
)
REQUIRED_BOM_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "bom_item_identity",
    "item_name",
    "item_role",
    "structural_type",
    "derivation_mode",
    "applicability",
    "supporting_claims",
    "quantity",
    "parent_item",
    "material_unknown",
    "material_field_group",
    "unknown_values",
    "conflict_links",
    "gap_links",
    "human_review_decisions",
    "candidate_lifecycle",
    "audit_references",
)


class BomIntegratorError(ValueError):
    """Raised when BOM Item integration violates MVP conventions."""


def integrate_bom_item(
    root: Path | str,
    bom_item_id: str,
    claim_ids: Sequence[str] | str | None,
    item_name: str,
    item_role: str,
    structural_type: str,
    status: str = "candidate",
    derivation_mode: str = "claim_integrated",
    applicability: str = "unknown",
    quantity: Any = None,
    parent_item: Any = None,
    material_unknown_reason: str = "not yet evaluated",
    review_reference: str | None = None,
) -> dict[str, Any]:
    """Create a BOM Item from qualified or accepted Claims."""
    root_path = Path(root)
    _validate_object_id(bom_item_id, "bom_item_id")
    supporting_claims = _normalize_ids(claim_ids)
    if not supporting_claims:
        raise BomIntegratorError("claim_ids are required")

    claims = [_read_supported_claim(root_path, claim_id) for claim_id in supporting_claims]
    review_refs = [review_reference] if _has_text(review_reference) else []
    bom_item = {
        "object_type": BOM_OBJECT_TYPE,
        "object_id": bom_item_id,
        "status": status,
        "bom_item_identity": bom_item_id,
        "item_name": item_name,
        "item_role": item_role,
        "structural_type": structural_type,
        "derivation_mode": derivation_mode,
        "applicability": applicability,
        "supporting_claims": supporting_claims,
        "quantity": quantity,
        "parent_item": parent_item,
        "material_unknown": _material_unknown(material_unknown_reason),
        "material_field_group": _unknown_material_group(material_unknown_reason),
        "unknown_values": [],
        "conflict_links": [],
        "gap_links": [],
        "human_review_decisions": review_refs,
        "candidate_lifecycle": [],
        "audit_references": [],
    }
    if review_refs:
        bom_item["human_review_decision"] = review_reference

    validated = validate_bom_item_object(root_path, bom_item)
    _validate_confirmed_support(validated, claims, review_reference)

    try:
        created = create_object(root_path, BOM_STORE, bom_item_id, validated)
        audit_event = append_audit_event(
            root_path,
            _audit_event(
                root_path,
                bom_item_id,
                event="bom_item_created",
                prior_state={"object_id": bom_item_id, "status": "not_created"},
                resulting_state=created,
                reason="BOM Item created from supporting Claims.",
            ),
        )
        _create_lifecycle(
            root_path,
            target_id=bom_item_id,
            previous_state="not_created",
            resulting_state=created["status"],
            transition_reason="BOM Item created from supporting Claims.",
            triggering_claims=supporting_claims,
            audit_event=audit_event["object_id"],
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise BomIntegratorError(str(error)) from error
    return created


def read_bom_item(root: Path | str, bom_item_id: str) -> dict[str, Any]:
    """Read a BOM Item object."""
    _validate_object_id(bom_item_id, "bom_item_id")
    try:
        bom_item = read_object(root, BOM_STORE, bom_item_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise BomIntegratorError(str(error)) from error
    return validate_bom_item_object(root, bom_item)


def list_bom_items(root: Path | str) -> list[str]:
    """List BOM Item ids."""
    try:
        return list_objects(root, BOM_STORE)
    except ObjectStoreError as error:
        raise BomIntegratorError(str(error)) from error


def validate_bom_item_object(root: Path | str, bom_item_data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a BOM Item object without writing it."""
    if not isinstance(bom_item_data, Mapping):
        raise BomIntegratorError("BOM Item object must be a mapping")

    missing = [field for field in REQUIRED_BOM_FIELDS if field not in bom_item_data]
    if missing:
        raise BomIntegratorError(f"missing required BOM Item field: {missing[0]}")

    if bom_item_data["object_type"] != BOM_OBJECT_TYPE:
        raise BomIntegratorError("object_type must be BOM Item")

    bom_item_id = bom_item_data["object_id"]
    _validate_object_id(bom_item_id, "bom_item_id")

    for field in (
        "status",
        "item_name",
        "item_role",
        "structural_type",
        "derivation_mode",
        "applicability",
    ):
        if not _has_text(bom_item_data.get(field)):
            raise BomIntegratorError(f"{field} is required")

    if bom_item_data["status"] not in ALLOWED_BOM_STATUSES:
        raise BomIntegratorError("invalid BOM Item status")

    supporting_claims = bom_item_data.get("supporting_claims")
    if not isinstance(supporting_claims, list) or not supporting_claims:
        raise BomIntegratorError("supporting_claims must be a non-empty list")

    for field in DIRECT_SUPPORT_FIELDS:
        if field in bom_item_data and _has_non_empty_value(bom_item_data.get(field)):
            raise BomIntegratorError("BOM Item cannot contain direct Evidence shortcut fields")

    claims = [_read_supported_claim(root, claim_id) for claim_id in supporting_claims]
    review_reference = _first_review_reference(bom_item_data)
    _validate_confirmed_support(bom_item_data, claims, review_reference)

    if not isinstance(bom_item_data.get("material_unknown"), Mapping):
        raise BomIntegratorError("material_unknown must be explicit")
    if not _has_text(bom_item_data["material_unknown"].get("unknown_reason")):
        raise BomIntegratorError("material_unknown requires a reason")
    if not _has_text(bom_item_data["material_unknown"].get("unknown_target")):
        raise BomIntegratorError("material_unknown requires a target")
    if not isinstance(bom_item_data.get("material_field_group"), Mapping):
        raise BomIntegratorError("material_field_group is required")

    for field in (
        "unknown_values",
        "conflict_links",
        "gap_links",
        "human_review_decisions",
        "candidate_lifecycle",
        "audit_references",
    ):
        if not isinstance(bom_item_data.get(field), list):
            raise BomIntegratorError(f"{field} must be a list")

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, BOM_STORE, bom_item_id, dict(bom_item_data))
    except ObjectStoreError as error:
        raise BomIntegratorError(str(error)) from error


def update_bom_item_status(
    root: Path | str,
    bom_item_id: str,
    status: str,
    reason: str,
    review_reference: str | None = None,
) -> dict[str, Any]:
    """Update BOM Item status and append Audit and lifecycle records."""
    if status not in ALLOWED_BOM_STATUSES:
        raise BomIntegratorError("invalid BOM Item status")
    if not _has_text(reason):
        raise BomIntegratorError("status update reason is required")

    prior = read_bom_item(root, bom_item_id)
    updated = dict(prior)
    updated["status"] = status
    if _has_text(review_reference):
        refs = list(updated.get("human_review_decisions", []))
        if review_reference not in refs:
            refs.append(review_reference)
        updated["human_review_decisions"] = refs
        updated["human_review_decision"] = review_reference

    result = validate_bom_item_object(root, updated)
    try:
        created = create_object(root, BOM_STORE, bom_item_id, result)
        audit_event = append_audit_event(
            root,
            _audit_event(
                root,
                bom_item_id,
                event="bom_item_status_changed",
                prior_state=prior,
                resulting_state=created,
                reason=reason,
            ),
        )
        _create_lifecycle(
            root,
            target_id=bom_item_id,
            previous_state=prior["status"],
            resulting_state=created["status"],
            transition_reason=reason,
            triggering_claims=created["supporting_claims"],
            audit_event=audit_event["object_id"],
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise BomIntegratorError(str(error)) from error
    return created


def _read_supported_claim(root: Path | str, claim_id: Any) -> dict[str, Any]:
    _validate_object_id(claim_id, "claim_id")
    try:
        claim = read_claim(root, claim_id)
    except ClaimCreatorError as error:
        raise BomIntegratorError("supporting Claim does not exist") from error
    if claim.get("object_type") != "Claim":
        raise BomIntegratorError("supporting object must be a Claim")
    if claim.get("status") not in ALLOWED_CLAIM_STATUSES:
        raise BomIntegratorError("Claim status is not eligible for BOM Item integration")
    if not (
        _has_non_empty_value(claim.get("supporting_evidence"))
        or _has_non_empty_value(claim.get("inference_justification"))
    ):
        raise BomIntegratorError("Claim must have support before BOM Item integration")
    return claim


def _validate_confirmed_support(
    bom_item_data: Mapping[str, Any],
    claims: Sequence[Mapping[str, Any]],
    review_reference: str | None,
) -> None:
    if bom_item_data.get("status") != "confirmed":
        return
    if _has_text(review_reference):
        return
    if any(_has_non_empty_value(claim.get("supporting_evidence")) for claim in claims):
        return
    raise BomIntegratorError("confirmed BOM Item requires Evidence-supported Claim or Review")


def _create_lifecycle(
    root: Path | str,
    target_id: str,
    previous_state: str,
    resulting_state: str,
    transition_reason: str,
    triggering_claims: Sequence[str],
    audit_event: str,
) -> dict[str, Any]:
    lifecycle_id = _next_lifecycle_id(root, target_id)
    lifecycle = {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": lifecycle_id,
        "status": "recorded",
        "lifecycle_target": target_id,
        "current_state": resulting_state,
        "previous_state": previous_state,
        "resulting_state": resulting_state,
        "transition_reason": transition_reason,
        "triggering_claims": list(triggering_claims),
        "audit_event": audit_event,
    }
    try:
        return create_object(root, LIFECYCLE_STORE, lifecycle_id, lifecycle)
    except ObjectStoreError as error:
        raise BomIntegratorError(str(error)) from error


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
        "trigger": "bom_integrator",
        "reason": reason,
        "ordering_information": ordering,
        "component": "bom_integrator",
    }


def _material_unknown(reason: str) -> dict[str, str]:
    if not _has_text(reason):
        raise BomIntegratorError("material_unknown_reason is required")
    return {
        "unknown_target": "material field group",
        "unknown_reason": reason,
        "status": "open unknown",
    }


def _unknown_material_group(reason: str) -> dict[str, dict[str, Any]]:
    fields = (
        "material_category",
        "material_name",
        "material_grade",
        "material_composition",
        "coating_surface_finish",
    )
    return {
        field: {
            "status": "unknown",
            "unknown_reason": reason,
        }
        for field in fields
    }


def _first_review_reference(bom_item_data: Mapping[str, Any]) -> str | None:
    if _has_text(bom_item_data.get("human_review_decision")):
        return str(bom_item_data["human_review_decision"])
    refs = bom_item_data.get("human_review_decisions")
    if isinstance(refs, list):
        for ref in refs:
            if _has_text(ref):
                return str(ref)
    return None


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


def _next_lifecycle_id(root: Path | str, bom_item_id: str) -> str:
    lifecycle_dir = Path(root) / "stores" / LIFECYCLE_STORE
    lifecycle_dir.mkdir(parents=True, exist_ok=True)
    sequence = len(list(lifecycle_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(bom_item_id)
    while True:
        lifecycle_id = f"lifecycle_{safe_id}_{sequence:06d}"
        if not (lifecycle_dir / f"{lifecycle_id}.json").exists():
            return lifecycle_id
        sequence += 1


def _normalize_ids(value: Sequence[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise BomIntegratorError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise BomIntegratorError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise BomIntegratorError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise BomIntegratorError(f"{field_name} cannot be hidden path syntax")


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
    parser = argparse.ArgumentParser(description="Integrate and update BOM Item objects.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    integrate_parser = subparsers.add_parser("integrate-bom-item")
    integrate_parser.add_argument("--root", default=".")
    integrate_parser.add_argument("--bom-item-id", required=True)
    integrate_parser.add_argument("--claim-id", action="append", dest="claim_ids", required=True)
    integrate_parser.add_argument("--item-name", required=True)
    integrate_parser.add_argument("--item-role", required=True)
    integrate_parser.add_argument("--structural-type", required=True)
    integrate_parser.add_argument("--status", default="candidate")
    integrate_parser.add_argument("--derivation-mode", default="claim_integrated")
    integrate_parser.add_argument("--applicability", default="unknown")
    integrate_parser.add_argument("--quantity")
    integrate_parser.add_argument("--parent-item")
    integrate_parser.add_argument("--material-unknown-reason", default="not yet evaluated")
    integrate_parser.add_argument("--review-reference")

    update_parser = subparsers.add_parser("update-bom-item-status")
    update_parser.add_argument("--root", default=".")
    update_parser.add_argument("--bom-item-id", required=True)
    update_parser.add_argument("--status", required=True)
    update_parser.add_argument("--reason", required=True)
    update_parser.add_argument("--review-reference")

    list_parser = subparsers.add_parser("list-bom-items")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "integrate-bom-item":
            result = integrate_bom_item(
                root=args.root,
                bom_item_id=args.bom_item_id,
                claim_ids=args.claim_ids,
                item_name=args.item_name,
                item_role=args.item_role,
                structural_type=args.structural_type,
                status=args.status,
                derivation_mode=args.derivation_mode,
                applicability=args.applicability,
                quantity=args.quantity,
                parent_item=args.parent_item,
                material_unknown_reason=args.material_unknown_reason,
                review_reference=args.review_reference,
            )
        elif args.command == "update-bom-item-status":
            result = update_bom_item_status(
                args.root,
                args.bom_item_id,
                args.status,
                args.reason,
                review_reference=args.review_reference,
            )
        else:
            result = list_bom_items(args.root)
    except BomIntegratorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

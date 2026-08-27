"""Claim object creation and validation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.evidence_creator import EvidenceCreatorError, read_evidence
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object


CLAIM_STORE = "claim"
CLAIM_OBJECT_TYPE = "Claim"
REQUIRED_CLAIM_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "claim_identity",
    "claim_statement",
    "claim_type",
    "target_object",
    "target_field_or_relation",
    "claim_value",
    "applicability",
    "supporting_evidence",
    "inference_justification",
    "atomicity_status",
    "target_alignment",
    "confidence",
    "conflict_participation",
    "related_bom_items",
)
ALLOWED_CLAIM_STATUSES = {
    "candidate",
    "qualified",
    "rejected",
    "unresolved",
    "decomposed",
    "superseded",
    "accepted",
    "review_required",
}
PROMOTED_STATUSES = {"qualified", "accepted"}
SUMMARY_TYPES = {"summary", "summary_as_claim", "document_summary"}
BACKGROUND_TYPES = {"background", "background_as_claim", "context_background"}


class ClaimCreatorError(ValueError):
    """Raised when Claim creation or status updates violate MVP conventions."""


def create_claim(
    root: Path | str,
    claim_id: str,
    evidence_ids: Sequence[str] | str | None,
    claim_statement: str,
    claim_type: str,
    target_object: str,
    target_field_or_relation: str,
    claim_value: Any,
    applicability: str = "unknown",
    status: str = "candidate",
    atomicity_status: str = "atomic_candidate",
    target_alignment: str = "target_aligned",
    confidence: Any = None,
    inference_justification: Any = None,
) -> dict[str, Any]:
    """Create a Claim object from Evidence links or inference justification."""
    root_path = Path(root)
    _validate_object_id(claim_id, "claim_id")
    supporting_evidence = _normalize_evidence_ids(evidence_ids)

    claim = {
        "object_type": CLAIM_OBJECT_TYPE,
        "object_id": claim_id,
        "status": status,
        "claim_identity": claim_id,
        "claim_statement": claim_statement,
        "claim_type": claim_type,
        "target_object": target_object,
        "target_field_or_relation": target_field_or_relation,
        "claim_value": claim_value,
        "applicability": applicability,
        "supporting_evidence": supporting_evidence,
        "inference_justification": inference_justification,
        "atomicity_status": atomicity_status,
        "target_alignment": target_alignment,
        "confidence": confidence,
        "conflict_participation": [],
        "related_bom_items": [],
    }
    validated = validate_claim_object(root_path, claim)

    try:
        created = create_object(root_path, CLAIM_STORE, claim_id, validated)
        append_audit_event(
            root_path,
            _audit_event(
                root_path,
                claim_id,
                event="claim_created",
                prior_state={"object_id": claim_id, "status": "not_created"},
                resulting_state=created,
                reason="Claim object created from Evidence or inference justification.",
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise ClaimCreatorError(str(error)) from error
    return created


def read_claim(root: Path | str, claim_id: str) -> dict[str, Any]:
    """Read a Claim object."""
    _validate_object_id(claim_id, "claim_id")
    try:
        claim = read_object(root, CLAIM_STORE, claim_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise ClaimCreatorError(str(error)) from error
    return validate_claim_object(root, claim)


def list_claims(root: Path | str) -> list[str]:
    """List Claim object ids."""
    try:
        return list_objects(root, CLAIM_STORE)
    except ObjectStoreError as error:
        raise ClaimCreatorError(str(error)) from error


def validate_claim_object(root: Path | str, claim_data: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a Claim object without writing it."""
    if not isinstance(claim_data, Mapping):
        raise ClaimCreatorError("Claim object must be a mapping")

    missing = [field for field in REQUIRED_CLAIM_FIELDS if field not in claim_data]
    if missing:
        raise ClaimCreatorError(f"missing required Claim field: {missing[0]}")

    if claim_data["object_type"] != CLAIM_OBJECT_TYPE:
        raise ClaimCreatorError("object_type must be Claim")

    claim_id = claim_data["object_id"]
    _validate_object_id(claim_id, "claim_id")

    for field in (
        "status",
        "claim_statement",
        "claim_type",
        "target_object",
        "target_field_or_relation",
        "applicability",
    ):
        if not _has_text(claim_data.get(field)):
            raise ClaimCreatorError(f"{field} is required")

    if claim_data["status"] not in ALLOWED_CLAIM_STATUSES:
        raise ClaimCreatorError("invalid Claim status")

    if not _has_non_empty_value(claim_data.get("claim_value")):
        raise ClaimCreatorError("claim_value is required")

    _reject_summary_or_background(claim_data)
    _validate_quality_gate_fields(claim_data)

    supporting_evidence = claim_data.get("supporting_evidence")
    if not isinstance(supporting_evidence, list):
        raise ClaimCreatorError("supporting_evidence must be a list")
    for evidence_id in supporting_evidence:
        if not isinstance(evidence_id, str):
            raise ClaimCreatorError("supporting_evidence entries must be ids")
        _read_evidence(root, evidence_id)

    if not supporting_evidence and not _has_non_empty_value(claim_data.get("inference_justification")):
        raise ClaimCreatorError("Claim requires supporting Evidence or inference justification")

    if claim_data["status"] in PROMOTED_STATUSES:
        _validate_promoted_claim(claim_data)

    if not isinstance(claim_data.get("conflict_participation"), list):
        raise ClaimCreatorError("conflict_participation must be a list")
    if not isinstance(claim_data.get("related_bom_items"), list):
        raise ClaimCreatorError("related_bom_items must be a list")

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, CLAIM_STORE, claim_id, dict(claim_data))
    except ObjectStoreError as error:
        raise ClaimCreatorError(str(error)) from error


def update_claim_status(
    root: Path | str,
    claim_id: str,
    status: str,
    reason: str,
) -> dict[str, Any]:
    """Update Claim status and append an Audit Event."""
    if status not in ALLOWED_CLAIM_STATUSES:
        raise ClaimCreatorError("invalid Claim status")
    if not _has_text(reason):
        raise ClaimCreatorError("status update reason is required")

    prior = read_claim(root, claim_id)
    updated = dict(prior)
    updated["status"] = status
    if status in PROMOTED_STATUSES:
        _validate_promoted_claim(updated)
    result = validate_claim_object(root, updated)

    try:
        created = create_object(root, CLAIM_STORE, claim_id, result)
        append_audit_event(
            root,
            _audit_event(
                root,
                claim_id,
                event="claim_status_changed",
                prior_state=prior,
                resulting_state=created,
                reason=reason,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise ClaimCreatorError(str(error)) from error
    return created


def _read_evidence(root: Path | str, evidence_id: str) -> dict[str, Any]:
    _validate_object_id(evidence_id, "evidence_id")
    try:
        return read_evidence(root, evidence_id)
    except EvidenceCreatorError as error:
        raise ClaimCreatorError("supporting Evidence does not exist") from error


def _validate_promoted_claim(claim_data: Mapping[str, Any]) -> None:
    if claim_data.get("atomicity_status") != "atomic_candidate":
        raise ClaimCreatorError("non-atomic Claim cannot be promoted")
    if claim_data.get("target_alignment") != "target_aligned":
        raise ClaimCreatorError("off-target Claim cannot be promoted")


def _validate_quality_gate_fields(claim_data: Mapping[str, Any]) -> None:
    atomicity = claim_data.get("atomicity_status")
    alignment = claim_data.get("target_alignment")
    if not _has_text(atomicity):
        raise ClaimCreatorError("atomicity_status is required")
    if not _has_text(alignment):
        raise ClaimCreatorError("target_alignment is required")


def _reject_summary_or_background(claim_data: Mapping[str, Any]) -> None:
    claim_type = str(claim_data.get("claim_type", "")).strip().lower()
    if claim_type in SUMMARY_TYPES:
        raise ClaimCreatorError("summary text cannot be treated as a Claim")
    if claim_type in BACKGROUND_TYPES:
        raise ClaimCreatorError("background text cannot be treated as a Claim")


def _audit_event(
    root: Path | str,
    claim_id: str,
    event: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
    reason: str,
) -> dict[str, Any]:
    audit_id, ordering = _next_audit_id(root, claim_id, event)
    return {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": claim_id,
        "audited_object_type": CLAIM_OBJECT_TYPE,
        "event": event,
        "prior_state": prior_state,
        "resulting_state": resulting_state,
        "trigger": "claim_creator",
        "reason": reason,
        "ordering_information": ordering,
        "component": "claim_creator",
    }


def _next_audit_id(root: Path | str, claim_id: str, event: str) -> tuple[str, int]:
    audit_dir = Path(root) / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(claim_id)
    while True:
        audit_id = f"audit_{safe_id}_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _normalize_evidence_ids(value: Sequence[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise ClaimCreatorError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise ClaimCreatorError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise ClaimCreatorError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise ClaimCreatorError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "claim"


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
    parser = argparse.ArgumentParser(description="Create, update, and list Claim objects.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-claim")
    create_parser.add_argument("--root", default=".")
    create_parser.add_argument("--claim-id", required=True)
    create_parser.add_argument("--evidence-id", action="append", dest="evidence_ids")
    create_parser.add_argument("--claim-statement", required=True)
    create_parser.add_argument("--claim-type", required=True)
    create_parser.add_argument("--target-object", required=True)
    create_parser.add_argument("--target-field-or-relation", required=True)
    create_parser.add_argument("--claim-value", required=True)
    create_parser.add_argument("--applicability", default="unknown")
    create_parser.add_argument("--status", default="candidate")
    create_parser.add_argument("--atomicity-status", default="atomic_candidate")
    create_parser.add_argument("--target-alignment", default="target_aligned")
    create_parser.add_argument("--confidence")
    create_parser.add_argument("--inference-justification")

    update_parser = subparsers.add_parser("update-claim-status")
    update_parser.add_argument("--root", default=".")
    update_parser.add_argument("--claim-id", required=True)
    update_parser.add_argument("--status", required=True)
    update_parser.add_argument("--reason", required=True)

    list_parser = subparsers.add_parser("list-claims")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "create-claim":
            result = create_claim(
                root=args.root,
                claim_id=args.claim_id,
                evidence_ids=args.evidence_ids,
                claim_statement=args.claim_statement,
                claim_type=args.claim_type,
                target_object=args.target_object,
                target_field_or_relation=args.target_field_or_relation,
                claim_value=args.claim_value,
                applicability=args.applicability,
                status=args.status,
                atomicity_status=args.atomicity_status,
                target_alignment=args.target_alignment,
                confidence=args.confidence,
                inference_justification=args.inference_justification,
            )
        elif args.command == "update-claim-status":
            result = update_claim_status(args.root, args.claim_id, args.status, args.reason)
        else:
            result = list_claims(args.root)
    except ClaimCreatorError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

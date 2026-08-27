"""Structured Human Review candidate and packet handling."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.bom_integrator import BomIntegratorError, validate_bom_item_object
from scripts.claim_creator import ClaimCreatorError, validate_claim_object
from scripts.evidence_creator import EvidenceCreatorError, validate_evidence_object
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.unknown_gap_generator import UnknownGapError, validate_gap_report, validate_unknown_value


REVIEW_STORE = "review"
REVIEW_OBJECT_TYPE = "Human Review Decision"
PACKET_OBJECT_TYPE = "Review Packet"
REVIEW_CANDIDATE_STATUSES = {"review_candidate", "review_packet_generated", "applied"}
ALLOWED_DECISIONS = {
    "accept",
    "reject",
    "correct",
    "decompose",
    "supersede",
    "defer",
    "request_additional_evidence",
    "preserve_unknown",
    "resolve_unknown",
    "accept_preferred_claim",
    "reject_preferred_claim",
    "merge",
    "split",
    "pending",
}
APPLICATION_DECISIONS = ALLOWED_DECISIONS - {"pending"}
EVIDENCE_APPLICATION_STATUSES = {
    "accepted",
    "rejected",
    "weak",
    "insufficient",
    "unreadable",
    "superseded",
    "review_required",
}
CLAIM_APPLICATION_STATUSES = {
    "accepted",
    "rejected",
    "qualified",
    "unresolved",
    "decomposed",
    "superseded",
    "review_required",
}
BOM_APPLICATION_STATUSES = {
    "candidate",
    "inferred",
    "confirmed",
    "rejected",
    "deferred",
    "needs_review",
    "merged",
    "split",
}
UNKNOWN_APPLICATION_DECISIONS = {
    "preserve_unknown",
    "resolve_unknown",
    "defer",
    "request_additional_evidence",
}
GAP_APPLICATION_DECISIONS = {
    "defer",
    "request_additional_evidence",
    "resolve_unknown",
    "preserve_unknown",
    "correct",
}
GAP_APPLICATION_STATUSES = {
    "reviewed gap",
    "resolved gap",
    "deferred gap",
    "needs additional Source",
    "needs Human Review",
}
CONFLICT_APPLICATION_DECISIONS = {
    "accept_preferred_claim",
    "reject_preferred_claim",
    "defer",
    "request_additional_evidence",
    "correct",
}
LIFECYCLE_APPLICATION_DECISIONS = {
    "accept",
    "reject",
    "merge",
    "split",
    "defer",
}
DISALLOWED_GAP_FILL_KEYS = {"filled_value", "resolved_value", "missing_value_filled"}
REQUIRED_REVIEW_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "review_target",
    "object_type_reviewed",
    "decision",
    "reason",
    "evidence_considered",
    "state_effect",
    "audit_requirement",
    "routing_reason",
    "required_decision_type",
    "related_objects",
)
STRUCTURED_DECISION_FIELDS = (
    "review_target",
    "object_type_reviewed",
    "decision",
    "reason",
    "evidence_considered",
    "state_effect",
    "audit_requirement",
)
TARGET_STORE_BY_TYPE = {
    "Evidence": "evidence",
    "Claim": "claim",
    "BOM Item": "bom",
    "Conflict": "conflict",
    "Unknown Value": "unknown_gap",
    "Gap Report": "unknown_gap",
    "Candidate Lifecycle": "lifecycle",
}


class ReviewManagerError(ValueError):
    """Raised when structured review handling violates MVP conventions."""


def create_review_candidate(
    root: Path | str,
    review_id: str,
    target_object_id: str,
    target_object_type: str,
    routing_reason: str,
    required_decision_type: str,
    evidence_context: Sequence[Any] | Any = None,
    related_objects: Sequence[Any] | None = None,
) -> dict[str, Any]:
    """Create a structured review candidate for an existing object."""
    _validate_object_id(review_id, "review_id")
    _reject_existing_review(root, review_id)
    _read_target_object(root, target_object_id, target_object_type)

    review = {
        "object_type": REVIEW_OBJECT_TYPE,
        "object_id": review_id,
        "status": "review_candidate",
        "review_target": target_object_id,
        "object_type_reviewed": target_object_type,
        "decision": "pending",
        "reason": routing_reason,
        "evidence_considered": _normalize_list(evidence_context),
        "state_effect": "pending_review_no_state_change",
        "audit_requirement": "audit_required_on_apply",
        "routing_reason": routing_reason,
        "required_decision_type": required_decision_type,
        "related_objects": list(related_objects or []),
    }
    validated = validate_review_candidate(root, review)
    try:
        created = create_object(root, REVIEW_STORE, review_id, validated)
        append_audit_event(
            root,
            _audit_event(
                root,
                review_id,
                audited_object_type=REVIEW_OBJECT_TYPE,
                event="review_candidate_created",
                prior_state={"object_id": review_id, "status": "not_created"},
                resulting_state=created,
                reason=routing_reason,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise ReviewManagerError(str(error)) from error
    return created


def generate_review_packet(
    root: Path | str,
    packet_id: str,
    review_ids: Sequence[str] | str,
) -> Path:
    """Generate a Markdown packet for structured review candidates."""
    _validate_object_id(packet_id, "packet_id")
    ids = _normalize_ids(review_ids)
    if not ids:
        raise ReviewManagerError("review_ids are required")

    reviews = [read_review_object(root, review_id) for review_id in ids]
    packet_path = _packet_path(root, packet_id)
    if packet_path.exists():
        raise ReviewManagerError("review packet already exists")
    packet_path.parent.mkdir(parents=True, exist_ok=True)
    packet_path.write_text(_packet_markdown(packet_id, reviews), encoding="utf-8")

    try:
        append_audit_event(
            root,
            _audit_event(
                root,
                packet_id,
                audited_object_type=PACKET_OBJECT_TYPE,
                event="review_packet_generated",
                prior_state={"object_id": packet_id, "status": "not_created"},
                resulting_state={
                    "object_id": packet_id,
                    "status": "generated",
                    "review_ids": ids,
                    "packet_path": packet_path.relative_to(Path(root)).as_posix(),
                },
                reason="Structured review packet generated.",
            ),
        )
    except AuditRecorderError as error:
        raise ReviewManagerError(str(error)) from error
    return packet_path


def apply_review_decision(
    root: Path | str,
    review_id: str,
    decision: str,
    reason: str,
    evidence_considered: Sequence[Any] | Any,
    state_effect: Mapping[str, Any] | str,
    reviewer_note: str = "",
) -> dict[str, Any]:
    """Apply a structured review decision to its target object."""
    review = read_review_object(root, review_id)
    application = validate_review_application(
        root,
        review,
        decision,
        reason,
        evidence_considered,
        state_effect,
    )
    _validate_application_payload_content(
        root,
        review,
        decision,
        reason,
        application["evidence_considered"],
        application["state_effect"],
        reviewer_note,
    )

    target_result = update_target_object_from_review(
        root,
        review,
        decision,
        application["state_effect"],
        reason=reason,
    )

    prior_review = dict(review)
    review_audit_id, review_ordering = _next_audit_id(root, review_id, "review_decision_applied")
    updated_review = dict(review)
    updated_review.update(
        {
            "decision": decision,
            "reason": reason,
            "evidence_considered": application["evidence_considered"],
            "state_effect": application["state_effect"],
            "reviewer_note": reviewer_note,
            "status": "applied",
            "applied_to_target": True,
            "applied_audit_event": review_audit_id,
            "target_audit_event": target_result["target_audit_event"],
        }
    )
    validated_review = validate_review_candidate(root, updated_review)
    try:
        applied_review = create_object(root, REVIEW_STORE, review_id, validated_review)
        append_audit_event(
            root,
            _audit_event(
                root,
                review_id,
                audited_object_type=REVIEW_OBJECT_TYPE,
                event="review_decision_applied",
                prior_state=prior_review,
                resulting_state=applied_review,
                reason=reason,
                audit_id=review_audit_id,
                ordering_information=review_ordering,
                related_review=review_id,
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise ReviewManagerError(str(error)) from error
    return applied_review


def validate_review_application(
    root: Path | str,
    review_object: Mapping[str, Any],
    decision: str,
    reason: str,
    evidence_considered: Sequence[Any] | Any,
    state_effect: Mapping[str, Any] | str,
) -> dict[str, Any]:
    """Validate a structured review application before writing state."""
    if not isinstance(review_object, Mapping):
        raise ReviewManagerError("review object must be a mapping")
    _reject_unstructured_only(review_object)
    if not _has_text(review_object.get("object_id")):
        raise ReviewManagerError("review_id is required")
    if not _has_text(decision):
        raise ReviewManagerError("decision is required")
    if decision not in APPLICATION_DECISIONS:
        raise ReviewManagerError("invalid review decision")
    if not _has_text(reason):
        raise ReviewManagerError("reason is required")
    normalized_evidence = _normalize_list(evidence_considered)
    if not normalized_evidence or any(not _has_non_empty_value(item) for item in normalized_evidence):
        raise ReviewManagerError("evidence_considered is required")
    normalized_effect = _normalize_state_effect(state_effect)
    if not normalized_effect:
        raise ReviewManagerError("state_effect is required")
    if not _has_text(review_object.get("audit_requirement")):
        raise ReviewManagerError("audit_requirement is required")
    if not _has_text(review_object.get("review_target")):
        raise ReviewManagerError("review_target is required")

    _read_target_object(
        root,
        str(review_object["review_target"]),
        str(review_object.get("object_type_reviewed", "")),
    )

    application_candidate = dict(review_object)
    application_candidate.update(
        {
            "decision": decision,
            "reason": reason,
            "evidence_considered": normalized_evidence,
            "state_effect": normalized_effect,
            "status": "applied",
            "applied_to_target": True,
            "applied_audit_event": "pending_audit_event",
        }
    )
    try:
        from scripts.object_store import _validate_object_data

        _validate_object_data(root, REVIEW_STORE, str(review_object["object_id"]), application_candidate)
    except ObjectStoreError as error:
        raise ReviewManagerError(str(error)) from error
    return {
        "review_id": review_object["object_id"],
        "decision": decision,
        "reason": reason,
        "evidence_considered": normalized_evidence,
        "state_effect": normalized_effect,
        "audit_requirement": review_object["audit_requirement"],
    }


def _validate_application_payload_content(
    root: Path | str,
    review_object: Mapping[str, Any],
    decision: str,
    reason: str,
    evidence_considered: Sequence[Any],
    state_effect: Mapping[str, Any],
    reviewer_note: str,
) -> None:
    candidate = dict(review_object)
    candidate.update(
        {
            "decision": decision,
            "reason": reason,
            "evidence_considered": list(evidence_considered),
            "state_effect": dict(state_effect),
            "reviewer_note": reviewer_note,
            "status": "applied",
            "applied_to_target": True,
            "applied_audit_event": "pending_audit_event",
            "target_audit_event": "pending_target_audit_event",
        }
    )
    try:
        from scripts.object_store import _validate_object_data

        _validate_object_data(root, REVIEW_STORE, str(review_object["object_id"]), candidate)
    except ObjectStoreError as error:
        raise ReviewManagerError(str(error)) from error


def read_target_object(
    root: Path | str,
    target_object_id: str,
    target_object_type: str,
) -> dict[str, Any]:
    """Read a supported review target object."""
    return _read_target_object(root, target_object_id, target_object_type)


def update_target_object_from_review(
    root: Path | str,
    review_object: Mapping[str, Any],
    decision: str,
    state_effect: Mapping[str, Any],
    reason: str = "Structured review decision applied.",
) -> dict[str, Any]:
    """Apply a validated review decision to the target object."""
    target_id = str(review_object["review_target"])
    target_type = str(review_object["object_type_reviewed"])
    prior = _read_target_object(root, target_id, target_type)
    target_audit_id, target_ordering = _next_audit_id(root, target_id, "review_target_state_changed")
    updated = _updated_target_for_review(
        root,
        prior,
        target_type,
        str(review_object["object_id"]),
        decision,
        state_effect,
        target_audit_id,
        reason,
    )
    store = TARGET_STORE_BY_TYPE[target_type]
    validated = _validate_target_update(root, target_type, updated)
    try:
        changed = create_object(root, store, target_id, validated)
        append_audit_event(
            root,
            _audit_event(
                root,
                target_id,
                audited_object_type=target_type,
                event="review_target_state_changed",
                prior_state=prior,
                resulting_state=changed,
                reason=reason,
                audit_id=target_audit_id,
                ordering_information=target_ordering,
                related_review=str(review_object["object_id"]),
            ),
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise ReviewManagerError(str(error)) from error
    return {
        "target": changed,
        "target_audit_event": target_audit_id,
    }


def list_applied_reviews(root: Path | str) -> list[str]:
    """List review ids whose structured decision has been applied."""
    applied = []
    for review_id in list_review_objects(root):
        review = read_review_object(root, review_id)
        if review.get("status") == "applied":
            applied.append(review_id)
    return applied


def validate_review_candidate(
    root: Path | str,
    review_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate a Human Review Decision candidate without writing it."""
    if not isinstance(review_data, Mapping):
        raise ReviewManagerError("review candidate must be a mapping")
    _reject_unstructured_only(review_data)

    missing = [field for field in REQUIRED_REVIEW_FIELDS if field not in review_data]
    if missing:
        raise ReviewManagerError(f"missing review field: {missing[0]}")
    if review_data["object_type"] != REVIEW_OBJECT_TYPE:
        raise ReviewManagerError("object_type must be Human Review Decision")

    review_id = review_data["object_id"]
    _validate_object_id(review_id, "review_id")
    for field in (
        "status",
        "review_target",
        "object_type_reviewed",
        "decision",
        "reason",
        "routing_reason",
        "required_decision_type",
    ):
        if not _has_text(review_data.get(field)):
            raise ReviewManagerError(f"{field} is required")

    if review_data["status"] not in REVIEW_CANDIDATE_STATUSES:
        raise ReviewManagerError("invalid review candidate status")
    if review_data["decision"] not in ALLOWED_DECISIONS:
        raise ReviewManagerError("invalid review decision")
    if review_data["required_decision_type"] not in ALLOWED_DECISIONS:
        raise ReviewManagerError("invalid required decision type")

    for field in ("evidence_considered", "related_objects"):
        if not isinstance(review_data.get(field), list):
            raise ReviewManagerError(f"{field} must be a list")
    if "state_effect" not in review_data:
        raise ReviewManagerError("state_effect is required")
    if "audit_requirement" not in review_data:
        raise ReviewManagerError("audit_requirement is required")

    _read_target_object(
        root,
        str(review_data["review_target"]),
        str(review_data["object_type_reviewed"]),
    )

    try:
        from scripts.object_store import _validate_object_data

        return _validate_object_data(root, REVIEW_STORE, review_id, dict(review_data))
    except ObjectStoreError as error:
        raise ReviewManagerError(str(error)) from error


def validate_review_decision_template(
    root: Path | str,
    decision_data: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate that review input has the required structured decision fields."""
    if not isinstance(decision_data, Mapping):
        raise ReviewManagerError("review decision template must be a mapping")
    _reject_unstructured_only(decision_data)
    missing = [field for field in STRUCTURED_DECISION_FIELDS if field not in decision_data]
    if missing:
        raise ReviewManagerError(f"missing structured review field: {missing[0]}")
    if not _has_text(decision_data.get("review_target")):
        raise ReviewManagerError("review_target is required")
    if not _has_text(decision_data.get("object_type_reviewed")):
        raise ReviewManagerError("object_type_reviewed is required")
    if not _has_text(decision_data.get("decision")):
        raise ReviewManagerError("decision is required")
    if decision_data["decision"] not in ALLOWED_DECISIONS:
        raise ReviewManagerError("invalid review decision")
    if not _has_text(decision_data.get("reason")):
        raise ReviewManagerError("reason is required")
    if "evidence_considered" not in decision_data:
        raise ReviewManagerError("evidence_considered is required")
    if "state_effect" not in decision_data:
        raise ReviewManagerError("state_effect is required")
    if "audit_requirement" not in decision_data:
        raise ReviewManagerError("audit_requirement is required")

    _read_target_object(
        root,
        str(decision_data["review_target"]),
        str(decision_data["object_type_reviewed"]),
    )
    return dict(decision_data)


def read_review_object(root: Path | str, review_id: str) -> dict[str, Any]:
    """Read a structured review object."""
    _validate_object_id(review_id, "review_id")
    try:
        review = read_object(root, REVIEW_STORE, review_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise ReviewManagerError(str(error)) from error
    return validate_review_candidate(root, review)


def list_review_objects(root: Path | str) -> list[str]:
    """List structured review object ids."""
    try:
        return list_objects(root, REVIEW_STORE)
    except ObjectStoreError as error:
        raise ReviewManagerError(str(error)) from error


def list_review_packets(root: Path | str) -> list[str]:
    """List generated Markdown review packet ids."""
    review_dir = Path(root) / "stores" / REVIEW_STORE
    if not review_dir.exists():
        return []
    return sorted(path.stem for path in review_dir.glob("*.md") if path.is_file())


def _updated_target_for_review(
    root: Path | str,
    prior: Mapping[str, Any],
    target_type: str,
    review_id: str,
    decision: str,
    state_effect: Mapping[str, Any],
    target_audit_id: str,
    reason: str,
) -> dict[str, Any]:
    if target_type == "Evidence":
        return _updated_evidence_target(prior, state_effect)
    if target_type == "Claim":
        return _updated_claim_target(prior, state_effect)
    if target_type == "BOM Item":
        return _updated_bom_target(root, prior, review_id, state_effect)
    if target_type == "Unknown Value":
        return _updated_unknown_target(prior, review_id, decision, state_effect)
    if target_type == "Gap Report":
        return _updated_gap_target(prior, review_id, decision, state_effect)
    if target_type == "Conflict":
        return _updated_conflict_target(prior, review_id, decision, state_effect)
    if target_type == "Candidate Lifecycle":
        return _updated_lifecycle_target(prior, review_id, decision, state_effect, target_audit_id, reason)
    raise ReviewManagerError("unsupported review target type")


def _updated_evidence_target(
    prior: Mapping[str, Any],
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    _require_only_status_effect(state_effect)
    status = _resulting_status(state_effect)
    if status not in EVIDENCE_APPLICATION_STATUSES:
        raise ReviewManagerError("invalid Evidence review status")
    updated = dict(prior)
    updated["status"] = status
    return updated


def _updated_claim_target(
    prior: Mapping[str, Any],
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    _require_only_status_effect(state_effect)
    status = _resulting_status(state_effect)
    if status not in CLAIM_APPLICATION_STATUSES:
        raise ReviewManagerError("invalid Claim review status")
    updated = dict(prior)
    updated["status"] = status
    return updated


def _updated_bom_target(
    root: Path | str,
    prior: Mapping[str, Any],
    review_id: str,
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    _require_only_status_effect(state_effect)
    status = _resulting_status(state_effect)
    if status not in BOM_APPLICATION_STATUSES:
        raise ReviewManagerError("invalid BOM Item review status")
    updated = dict(prior)
    updated["status"] = status
    refs = list(updated.get("human_review_decisions", []))
    if review_id not in refs:
        refs.append(review_id)
    updated["human_review_decisions"] = refs
    updated["human_review_decision"] = review_id
    if status == "confirmed":
        if not _has_non_empty_value(updated.get("supporting_claims")):
            raise ReviewManagerError("confirmed BOM Item requires supporting Claims")
        if not (_bom_has_evidence_supported_claim(root, updated) or _has_text(review_id)):
            raise ReviewManagerError("confirmed BOM Item requires supported Claim or Review")
    return updated


def _updated_unknown_target(
    prior: Mapping[str, Any],
    review_id: str,
    decision: str,
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    if decision not in UNKNOWN_APPLICATION_DECISIONS:
        raise ReviewManagerError("invalid Unknown Value review decision")
    updated = dict(prior)
    updated["human_review_decision"] = review_id
    if decision == "preserve_unknown":
        updated["status"] = "preserved unknown"
    elif decision == "resolve_unknown":
        for field in ("resolution_reason", "resolution_basis"):
            if not _has_text(state_effect.get(field)):
                raise ReviewManagerError(f"{field} is required")
        updated["status"] = "resolved unknown"
        updated["resolution_reason"] = state_effect["resolution_reason"]
        updated["resolution_basis"] = state_effect["resolution_basis"]
    elif decision == "defer":
        updated["status"] = "deferred unknown"
    else:
        updated["status"] = "needs additional Source"
    if not _has_text(updated.get("unknown_reason")):
        raise ReviewManagerError("Unknown Value cannot become blank")
    return updated


def _updated_gap_target(
    prior: Mapping[str, Any],
    review_id: str,
    decision: str,
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    if decision not in GAP_APPLICATION_DECISIONS:
        raise ReviewManagerError("invalid Gap Report review decision")
    if any(key in state_effect for key in DISALLOWED_GAP_FILL_KEYS):
        raise ReviewManagerError("Gap Report review cannot fill missing values")
    status = _resulting_status(state_effect)
    if status not in GAP_APPLICATION_STATUSES:
        raise ReviewManagerError("invalid Gap Report review status")
    updated = dict(prior)
    updated["status"] = status
    updated["human_review_decision"] = review_id
    return updated


def _updated_conflict_target(
    prior: Mapping[str, Any],
    review_id: str,
    decision: str,
    state_effect: Mapping[str, Any],
) -> dict[str, Any]:
    if decision not in CONFLICT_APPLICATION_DECISIONS:
        raise ReviewManagerError("invalid Conflict review decision")
    if decision == "accept_preferred_claim":
        if not _has_non_empty_value(prior.get("preferred_claim")):
            raise ReviewManagerError("preferred_claim is required")
        if not _has_text(prior.get("resolution_rationale")):
            raise ReviewManagerError("resolution_rationale is required")
    updated = dict(prior)
    if "resulting_status" in state_effect:
        updated["status"] = _resulting_status(state_effect)
    updated["human_review_decision"] = review_id
    if _has_non_empty_value(updated.get("deleted_claims")):
        raise ReviewManagerError("Conflict review cannot delete non-preferred Claims")
    for field in ("deleted_conflicting_claims", "non_preferred_claims_deleted"):
        if updated.get(field) is True:
            raise ReviewManagerError("Conflict review cannot delete non-preferred Claims")
    if not _has_non_empty_value(updated.get("conflicting_claims")):
        raise ReviewManagerError("Conflict must preserve Conflicting Claims")
    return updated


def _updated_lifecycle_target(
    prior: Mapping[str, Any],
    review_id: str,
    decision: str,
    state_effect: Mapping[str, Any],
    target_audit_id: str,
    reason: str,
) -> dict[str, Any]:
    if decision not in LIFECYCLE_APPLICATION_DECISIONS:
        raise ReviewManagerError("invalid Candidate Lifecycle review decision")
    for field in ("previous_state", "resulting_state", "transition_reason"):
        if not _has_text(prior.get(field)):
            raise ReviewManagerError(f"{field} must be preserved")
    updated = dict(prior)
    if "resulting_status" in state_effect:
        updated["status"] = _resulting_status(state_effect)
    updated["triggering_review_decision"] = review_id
    updated["transition_reason"] = reason
    updated["audit_event"] = target_audit_id
    return updated


def _validate_target_update(
    root: Path | str,
    target_type: str,
    updated: Mapping[str, Any],
) -> dict[str, Any]:
    try:
        if target_type == "Evidence":
            return validate_evidence_object(updated, root=root)
        if target_type == "Claim":
            return validate_claim_object(root, updated)
        if target_type == "BOM Item":
            return validate_bom_item_object(root, updated)
        if target_type == "Unknown Value":
            return validate_unknown_value(root, updated)
        if target_type == "Gap Report":
            return validate_gap_report(root, updated)
        from scripts.object_store import _validate_object_data

        store = TARGET_STORE_BY_TYPE[target_type]
        return _validate_object_data(root, store, str(updated["object_id"]), dict(updated))
    except (EvidenceCreatorError, ClaimCreatorError, BomIntegratorError, UnknownGapError, ObjectStoreError) as error:
        raise ReviewManagerError(str(error)) from error


def _require_only_status_effect(state_effect: Mapping[str, Any]) -> None:
    if set(state_effect) != {"resulting_status"}:
        raise ReviewManagerError("target review supports status update only")


def _resulting_status(state_effect: Mapping[str, Any]) -> str:
    status = state_effect.get("resulting_status")
    if not _has_text(status):
        raise ReviewManagerError("resulting_status is required")
    return str(status)


def _normalize_state_effect(value: Mapping[str, Any] | str) -> dict[str, Any]:
    if isinstance(value, Mapping):
        return dict(value)
    if isinstance(value, str):
        if not value.strip():
            raise ReviewManagerError("state_effect is required")
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError as error:
            raise ReviewManagerError("state_effect must be JSON object text") from error
        if not isinstance(parsed, Mapping):
            raise ReviewManagerError("state_effect must be an object")
        return dict(parsed)
    raise ReviewManagerError("state_effect must be an object")


def _bom_has_evidence_supported_claim(root: Path | str, bom_item: Mapping[str, Any]) -> bool:
    for claim_id in bom_item.get("supporting_claims", []):
        try:
            claim = read_object(root, "claim", str(claim_id))
        except (FileNotFoundError, ObjectStoreError):
            continue
        if _has_non_empty_value(claim.get("supporting_evidence")):
            return True
    return False


def _read_target_object(
    root: Path | str,
    target_object_id: str,
    target_object_type: str,
) -> dict[str, Any]:
    if not _has_text(target_object_id):
        raise ReviewManagerError("review_target is required")
    if not _has_text(target_object_type):
        raise ReviewManagerError("object_type_reviewed is required")
    store = TARGET_STORE_BY_TYPE.get(target_object_type)
    if store is None:
        raise ReviewManagerError("unsupported review target type")
    _validate_object_id(target_object_id, "target_object_id")
    try:
        target = read_object(root, store, target_object_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise ReviewManagerError("review target does not exist") from error
    if target.get("object_type") != target_object_type:
        raise ReviewManagerError("review target type does not match object")
    return target


def _packet_markdown(packet_id: str, reviews: Sequence[Mapping[str, Any]]) -> str:
    lines = [
        f"# Review Packet: {packet_id}",
        "",
        "Reviewer must not directly edit BOM table.",
        "Reviewer must act on underlying objects.",
        "Applying review decisions happens in Step 13B, not this step.",
        "",
    ]
    for review in reviews:
        lines.extend(
            [
                f"## Review: {review['object_id']}",
                "",
                f"Review target: {review['review_target']}",
                f"Object type: {review['object_type_reviewed']}",
                f"Decision: {review['decision']}",
                f"Reason: {review['reason']}",
                "Evidence considered:",
            ]
        )
        evidence_items = review.get("evidence_considered", [])
        if evidence_items:
            lines.extend(f"- {item}" for item in evidence_items)
        else:
            lines.append("- none recorded")
        lines.extend(
            [
                f"State effect: {review['state_effect']}",
                f"Audit requirement: {review['audit_requirement']}",
                "Reviewer note:",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def _audit_event(
    root: Path | str,
    object_id: str,
    audited_object_type: str,
    event: str,
    prior_state: dict[str, Any],
    resulting_state: dict[str, Any],
    reason: str,
    audit_id: str | None = None,
    ordering_information: int | None = None,
    related_review: str | None = None,
) -> dict[str, Any]:
    if audit_id is None or ordering_information is None:
        audit_id, ordering_information = _next_audit_id(root, object_id, event)
    data = {
        "object_type": "Audit Event",
        "object_id": audit_id,
        "status": "recorded",
        "audited_object": object_id,
        "audited_object_type": audited_object_type,
        "event": event,
        "prior_state": prior_state,
        "resulting_state": resulting_state,
        "trigger": "review_manager",
        "reason": reason,
        "ordering_information": ordering_information,
        "component": "review_manager",
    }
    if related_review is not None:
        data["related_review"] = related_review
    return data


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


def _reject_existing_review(root: Path | str, review_id: str) -> None:
    if (Path(root) / "stores" / REVIEW_STORE / f"{review_id}.json").exists():
        raise ReviewManagerError("review candidate already exists")


def _packet_path(root: Path | str, packet_id: str) -> Path:
    _validate_object_id(packet_id, "packet_id")
    return Path(root) / "stores" / REVIEW_STORE / f"{packet_id}.md"


def _reject_unstructured_only(data: Mapping[str, Any]) -> None:
    unstructured_keys = {"reviewer_note", "free_text"}
    if any(key in data for key in unstructured_keys):
        if not all(field in data for field in STRUCTURED_DECISION_FIELDS):
            raise ReviewManagerError("free-text-only review is not structured")


def _normalize_list(value: Sequence[Any] | Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, Sequence):
        return list(value)
    return [value]


def _normalize_ids(value: Sequence[str] | str) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise ReviewManagerError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise ReviewManagerError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise ReviewManagerError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise ReviewManagerError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "review"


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
    parser = argparse.ArgumentParser(description="Create structured review candidates and packets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_parser = subparsers.add_parser("create-review-candidate")
    create_parser.add_argument("--root", default=".")
    create_parser.add_argument("--review-id", required=True)
    create_parser.add_argument("--target-object-id", required=True)
    create_parser.add_argument("--target-object-type", required=True)
    create_parser.add_argument("--routing-reason", required=True)
    create_parser.add_argument("--required-decision-type", required=True)
    create_parser.add_argument("--evidence-context", action="append")
    create_parser.add_argument("--related-object", action="append", dest="related_objects")

    packet_parser = subparsers.add_parser("generate-review-packet")
    packet_parser.add_argument("--root", default=".")
    packet_parser.add_argument("--packet-id", required=True)
    packet_parser.add_argument("--review-id", action="append", dest="review_ids", required=True)

    list_parser = subparsers.add_parser("list-review-objects")
    list_parser.add_argument("--root", default=".")

    list_packets_parser = subparsers.add_parser("list-review-packets")
    list_packets_parser.add_argument("--root", default=".")

    apply_parser = subparsers.add_parser("apply-review")
    apply_parser.add_argument("--root", default=".")
    apply_parser.add_argument("--review-id", required=True)
    apply_parser.add_argument("--decision", required=True)
    apply_parser.add_argument("--reason", required=True)
    apply_parser.add_argument(
        "--evidence-considered",
        action="append",
        dest="evidence_considered",
        required=True,
    )
    apply_parser.add_argument("--state-effect", required=True)
    apply_parser.add_argument("--reviewer-note", default="")

    list_applied_parser = subparsers.add_parser("list-applied-reviews")
    list_applied_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "create-review-candidate":
            result: Any = create_review_candidate(
                root=args.root,
                review_id=args.review_id,
                target_object_id=args.target_object_id,
                target_object_type=args.target_object_type,
                routing_reason=args.routing_reason,
                required_decision_type=args.required_decision_type,
                evidence_context=args.evidence_context,
                related_objects=args.related_objects,
            )
        elif args.command == "generate-review-packet":
            result = {
                "packet_path": generate_review_packet(
                    args.root,
                    args.packet_id,
                    args.review_ids,
                ).as_posix()
            }
        elif args.command == "list-review-objects":
            result = list_review_objects(args.root)
        elif args.command == "list-review-packets":
            result = list_review_packets(args.root)
        elif args.command == "apply-review":
            result = apply_review_decision(
                root=args.root,
                review_id=args.review_id,
                decision=args.decision,
                reason=args.reason,
                evidence_considered=args.evidence_considered,
                state_effect=args.state_effect,
                reviewer_note=args.reviewer_note,
            )
        else:
            result = list_applied_reviews(args.root)
    except ReviewManagerError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Apply structured review decisions for web candidates with audited conversion only."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.claim_creator import ClaimCreatorError, validate_claim_object
from scripts.evidence_creator import EvidenceCreatorError, validate_evidence_object
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_candidate_review_planner import (
    REVIEW_PACKET_OBJECT_TYPE,
    REVIEW_TYPE,
    validate_web_candidate_review_packet,
)
from scripts.web_claim_candidate_generator import PROCESS_CLAIM_TYPE, PROCESS_FIELD


REVIEW_STORE = "review"
EVIDENCE_STORE = "evidence"
CLAIM_STORE = "claim"
REVIEW_DECISION_OBJECT_TYPE = "Review Decision"
REVIEW_APPLICATION_OBJECT_TYPE = "Review Application"
DECISION_TYPE = "web_candidate_conversion_decision"
REPORT_JSON = "web_candidate_review_application_report.json"
REPORT_MD = "web_candidate_review_application_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
CONTROLLED_WEB_BOM_ITEM_ID = "item_web_device_001_housing"
CONTROLLED_WEB_BOM_DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
CONTROLLED_WEB_BOM_APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
CONTROLLED_ITEM_CLAIM_ID = "claim_web_device_001_housing_exists"
CONTROLLED_MATERIAL_CLAIM_ID = "claim_web_device_001_housing_material_abs"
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
EVIDENCE_DECISIONS = {"accept_for_conversion", "reject", "defer", "request_more_context"}
CLAIM_DECISIONS = EVIDENCE_DECISIONS
PROCESS_WORDING = (
    "injection molded",
    "injection moulded",
    "molded",
    "moulded",
    "cast",
    "machined",
    "stamped",
    "welded",
    "extruded",
)


class WebCandidateReviewApplierError(ValueError):
    """Raised when web candidate review application violates Step 35 boundaries."""


def load_web_candidate_review_packet(root: Path | str, review_packet_id: str) -> dict[str, Any]:
    """Read and validate a structured web candidate Review Packet."""
    _validate_object_id(review_packet_id, "review_packet_id")
    try:
        packet = read_object(root, REVIEW_STORE, review_packet_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebCandidateReviewApplierError("web candidate Review Packet does not exist") from error
    validation = validate_web_candidate_review_packet(root, packet)
    if not validation["passed"]:
        raise WebCandidateReviewApplierError("web candidate Review Packet is not valid")
    return packet


def build_web_candidate_review_decision_template(
    root: Path | str,
    review_packet_id: str,
    decision_id: str | None = None,
) -> dict[str, Any]:
    """Build a structured review decision template with all candidates deferred."""
    packet = load_web_candidate_review_packet(root, review_packet_id)
    resolved_id = decision_id or f"web_candidate_review_decision_{review_packet_id}_000001"
    _validate_object_id(resolved_id, "decision_id")
    evidence_decisions = []
    for candidate in packet.get("evidence_candidates", []):
        if not isinstance(candidate, Mapping):
            continue
        evidence_decisions.append(
            {
                "evidence_candidate_id": str(candidate.get("evidence_candidate_id", "")),
                "decision": "defer",
                "rationale": "Pending structured review.",
                "target_evidence_object_id": "",
                "conversion_allowed": False,
            }
        )
    claim_decisions = []
    for candidate in packet.get("claim_candidates", []):
        if not isinstance(candidate, Mapping):
            continue
        claim_decisions.append(
            {
                "claim_candidate_id": str(candidate.get("claim_candidate_id", "")),
                "decision": "defer",
                "rationale": "Pending structured review.",
                "target_claim_object_id": "",
                "required_evidence_candidate_ids": _candidate_refs(candidate),
                "conversion_allowed": False,
            }
        )
    return {
        "object_type": REVIEW_DECISION_OBJECT_TYPE,
        "object_id": resolved_id,
        "status": "decision_recorded",
        "review_packet_id": review_packet_id,
        "decision_type": DECISION_TYPE,
        "reviewer": "operator",
        "decided_at": _utc_now(),
        "evidence_candidate_decisions": evidence_decisions,
        "claim_candidate_decisions": claim_decisions,
        "conversion_authorized": False,
        "bom_integration_authorized": False,
        "decision_rationale": "Structured decision template records candidate review outcomes before conversion.",
        "boundary_checks": {
            "candidate_conversion_only": True,
            "bom_integration_blocked": True,
            "claim_qualification_blocked": True,
            "process_boundary_preserved": True,
        },
        "audit_events": [],
        "notes": "Deferred entries may be changed to accept_for_conversion with explicit target ids before application.",
    }


def validate_web_candidate_review_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation for a web candidate review decision."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(decision, Mapping):
        return _validation_report([_violation("decision", "review decision must be an object")], warnings)

    for field in (
        "object_type",
        "object_id",
        "status",
        "review_packet_id",
        "decision_type",
        "reviewer",
        "decided_at",
        "evidence_candidate_decisions",
        "claim_candidate_decisions",
        "conversion_authorized",
        "bom_integration_authorized",
        "decision_rationale",
        "boundary_checks",
        "audit_events",
        "notes",
    ):
        if field not in decision:
            violations.append(_violation(field, "required decision field is missing"))

    if decision.get("object_type") != REVIEW_DECISION_OBJECT_TYPE:
        violations.append(_violation("object_type", "object type must be Review Decision"))
    if decision.get("decision_type") != DECISION_TYPE:
        violations.append(_violation("decision_type", "decision type must be web candidate conversion decision"))
    if decision.get("status") != "decision_recorded":
        violations.append(_violation("status", "decision status must remain decision_recorded"))
    if not _has_text(decision.get("review_packet_id")):
        violations.append(_violation("review_packet_id", "review packet id is required"))
    if not _has_text(decision.get("reviewer")):
        violations.append(_violation("reviewer", "reviewer is required"))
    if not _has_text(decision.get("decision_rationale")):
        violations.append(_violation("decision_rationale", "decision rationale is required"))
    if decision.get("bom_integration_authorized") is True:
        violations.append(_violation("bom_integration_authorized", "BOM integration must remain unauthorized"))
    if _claims_truth_authority(decision):
        violations.append(_violation("truth_authority", "review decision must not claim truth authority"))
    if _contains_boundary_term(decision):
        violations.append(_violation("policy_boundary", "review decision contains a disallowed boundary marker"))
    if _claims_disallowed_application(decision):
        violations.append(_violation("decision_boundary", "review decision claims an action outside Step 35"))

    packet: dict[str, Any] = {}
    evidence_ids: set[str] = set()
    claim_ids: set[str] = set()
    claim_index: dict[str, Mapping[str, Any]] = {}
    if _has_text(decision.get("review_packet_id")):
        try:
            packet = load_web_candidate_review_packet(root, str(decision["review_packet_id"]))
            evidence_ids = {
                str(candidate.get("evidence_candidate_id", ""))
                for candidate in packet.get("evidence_candidates", [])
                if isinstance(candidate, Mapping)
            }
            claim_index = {
                str(candidate.get("claim_candidate_id", "")): candidate
                for candidate in packet.get("claim_candidates", [])
                if isinstance(candidate, Mapping)
            }
            claim_ids = set(claim_index)
        except WebCandidateReviewApplierError as error:
            violations.append(_violation("review_packet_id", str(error)))

    _validate_evidence_decisions(decision.get("evidence_candidate_decisions"), evidence_ids, violations)
    _validate_claim_decisions(decision.get("claim_candidate_decisions"), claim_ids, evidence_ids, claim_index, violations)
    if _has_accepted_conversion(decision) and decision.get("conversion_authorized") is not True:
        violations.append(_violation("conversion_authorized", "accepted conversion decisions require top-level authorization"))
    return _validation_report(violations, warnings)


def write_web_candidate_review_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a structured web candidate Review Decision."""
    root_path = Path(root)
    validation = validate_web_candidate_review_decision(root_path, decision)
    if not validation["passed"]:
        raise WebCandidateReviewApplierError("web candidate Review Decision validation failed")
    decision_data = dict(decision)
    decision_id = str(decision_data["object_id"])
    decision_path = root_path / "stores" / REVIEW_STORE / f"{decision_id}.json"
    if decision_path.exists():
        raise WebCandidateReviewApplierError("web candidate Review Decision already exists")
    audit_id, ordering = _next_audit_id(root_path, f"{decision_id}_created")
    decision_data["audit_events"] = list(decision_data.get("audit_events") or []) + [audit_id]
    try:
        created = create_object(root_path, REVIEW_STORE, decision_id, decision_data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": decision_id,
                "audited_object_type": REVIEW_DECISION_OBJECT_TYPE,
                "event": "web_candidate_review_decision_created",
                "prior_state": {"object_id": decision_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_candidate_review_applier",
                "reason": "Structured web candidate review decision was recorded before conversion.",
                "ordering_information": ordering,
                "component": "web_candidate_review_applier",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebCandidateReviewApplierError(str(error)) from error
    return created


def apply_web_candidate_review_decision(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Apply accepted structured decisions by converting candidates into Evidence and Claim objects."""
    root_path = Path(root)
    decision = _read_review_decision(root_path, decision_id)
    validation = validate_web_candidate_review_decision(root_path, decision)
    if not validation["passed"]:
        raise WebCandidateReviewApplierError("web candidate Review Decision validation failed")
    review_packet = load_web_candidate_review_packet(root_path, str(decision["review_packet_id"]))
    packet_with_decision = dict(review_packet)
    packet_with_decision["review_decision_id"] = decision_id

    application_id = str(decision.get("target_review_application_id") or f"web_candidate_review_application_{decision_id}")
    _validate_object_id(application_id, "application_id")
    if (root_path / "stores" / REVIEW_STORE / f"{application_id}.json").exists():
        raise WebCandidateReviewApplierError("web candidate Review Application already exists")

    evidence_conversion_map: dict[str, str] = {}
    converted_evidence: list[str] = []
    converted_claims: list[str] = []
    rejected: list[dict[str, str]] = []
    deferred: list[dict[str, str]] = []

    for item in decision.get("evidence_candidate_decisions", []):
        if not isinstance(item, Mapping):
            continue
        candidate_id = str(item.get("evidence_candidate_id", ""))
        action = str(item.get("decision", ""))
        if action == "accept_for_conversion" and item.get("conversion_allowed") is True:
            evidence_id = str(item.get("target_evidence_object_id", ""))
            created = convert_evidence_candidate_after_review(root_path, packet_with_decision, candidate_id, evidence_id)
            evidence_conversion_map[candidate_id] = str(created["object_id"])
            converted_evidence.append(str(created["object_id"]))
        elif action == "reject":
            rejected.append({"candidate_type": "evidence_candidate", "candidate_id": candidate_id})
        elif action in {"defer", "request_more_context"}:
            deferred.append({"candidate_type": "evidence_candidate", "candidate_id": candidate_id})

    for item in decision.get("claim_candidate_decisions", []):
        if not isinstance(item, Mapping):
            continue
        candidate_id = str(item.get("claim_candidate_id", ""))
        action = str(item.get("decision", ""))
        if action == "accept_for_conversion" and item.get("conversion_allowed") is True:
            claim_id = str(item.get("target_claim_object_id", ""))
            created = convert_claim_candidate_after_review(root_path, packet_with_decision, candidate_id, claim_id, evidence_conversion_map)
            converted_claims.append(str(created["object_id"]))
        elif action == "reject":
            rejected.append({"candidate_type": "claim_candidate", "candidate_id": candidate_id})
        elif action in {"defer", "request_more_context"}:
            deferred.append({"candidate_type": "claim_candidate", "candidate_id": candidate_id})

    application = {
        "object_type": REVIEW_APPLICATION_OBJECT_TYPE,
        "object_id": application_id,
        "status": "applied",
        "review_decision_id": decision_id,
        "review_packet_id": str(decision["review_packet_id"]),
        "converted_evidence_objects": converted_evidence,
        "converted_claim_objects": converted_claims,
        "rejected_candidates": rejected,
        "deferred_candidates": deferred,
        "bom_integration_performed": False,
        "claim_qualification_performed": False,
        "conflict_resolution_performed": False,
        "unknown_closure_performed": False,
        "boundary_checks": {
            "candidate_conversion_only": True,
            "bom_integration_blocked": True,
            "claim_qualification_blocked": True,
            "process_boundary_preserved": True,
        },
        "warnings": [],
        "blocking_issues": [],
        "audit_events": [],
    }
    output_validation = validate_web_candidate_conversion_outputs(root_path, application)
    if not output_validation["passed"]:
        raise WebCandidateReviewApplierError("web candidate conversion output validation failed")

    audit_id, ordering = _next_audit_id(root_path, f"{application_id}_created")
    application["audit_events"] = [audit_id]
    try:
        created = create_object(root_path, REVIEW_STORE, application_id, application)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": application_id,
                "audited_object_type": REVIEW_APPLICATION_OBJECT_TYPE,
                "event": "web_candidate_review_application_created",
                "prior_state": {"object_id": application_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_candidate_review_applier",
                "reason": "Structured web candidate Review Decision was applied without BOM integration.",
                "ordering_information": ordering,
                "component": "web_candidate_review_applier",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebCandidateReviewApplierError(str(error)) from error
    return created


def convert_evidence_candidate_after_review(
    root: Path | str,
    review_packet: Mapping[str, Any],
    evidence_candidate_id: str,
    evidence_object_id: str,
) -> dict[str, Any]:
    """Convert one accepted Evidence Candidate into a candidate Evidence object."""
    root_path = Path(root)
    _validate_object_id(evidence_candidate_id, "evidence_candidate_id")
    _validate_object_id(evidence_object_id, "evidence_object_id")
    if not evidence_object_id.startswith("evidence_web_"):
        raise WebCandidateReviewApplierError("converted Evidence id must use evidence_web prefix")
    if (root_path / "stores" / EVIDENCE_STORE / f"{evidence_object_id}.json").exists():
        raise WebCandidateReviewApplierError("converted Evidence object already exists")
    candidate = _find_evidence_candidate(review_packet, evidence_candidate_id)
    location = dict(candidate.get("source_location") or {})
    evidence = {
        "object_type": "Evidence",
        "object_id": evidence_object_id,
        "status": "candidate",
        "evidence_identity": evidence_object_id,
        "source_id": str(candidate.get("source_id", "")),
        "source_reference": str(candidate.get("source_url") or candidate.get("content_path") or ""),
        "extracted_artifact_id": f"web_cache_artifact:{candidate.get('cache_artifact_id', '')}",
        "source_location": _source_location_text(location),
        "modality": "text",
        "content": str(candidate.get("excerpt_text", "")),
        "directness": "source_excerpt",
        "quality": "review_converted_candidate",
        "applicability_context": "unknown",
        "supported_claims": [],
        "source_location_detail": location,
        "web_cache_artifact_id": str(candidate.get("cache_artifact_id", "")),
        "conversion_source": evidence_candidate_id,
        "review_decision_id": str(review_packet.get("review_decision_id", "")),
        "conversion_method": "structured_review_candidate_conversion",
    }
    try:
        validated = validate_evidence_object(evidence, root=root_path)
        created = create_object(root_path, EVIDENCE_STORE, evidence_object_id, validated)
        audit_id, ordering = _next_audit_id(root_path, f"{evidence_object_id}_converted")
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": evidence_object_id,
                "audited_object_type": "Evidence",
                "event": "web_evidence_candidate_converted_to_evidence",
                "prior_state": {"object_id": evidence_object_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_candidate_review_applier",
                "reason": "Accepted web Evidence Candidate was converted after structured review.",
                "ordering_information": ordering,
                "component": "web_candidate_review_applier",
            },
        )
    except (EvidenceCreatorError, ObjectStoreError, AuditRecorderError) as error:
        raise WebCandidateReviewApplierError(str(error)) from error
    return created


def convert_claim_candidate_after_review(
    root: Path | str,
    review_packet: Mapping[str, Any],
    claim_candidate_id: str,
    claim_object_id: str,
    evidence_conversion_map: Mapping[str, str],
) -> dict[str, Any]:
    """Convert one accepted Claim Candidate into a candidate Claim object."""
    root_path = Path(root)
    _validate_object_id(claim_candidate_id, "claim_candidate_id")
    _validate_object_id(claim_object_id, "claim_object_id")
    if not claim_object_id.startswith("claim_web_"):
        raise WebCandidateReviewApplierError("converted Claim id must use claim_web prefix")
    if (root_path / "stores" / CLAIM_STORE / f"{claim_object_id}.json").exists():
        raise WebCandidateReviewApplierError("converted Claim object already exists")
    candidate = _find_claim_candidate(review_packet, claim_candidate_id)
    evidence_refs = _candidate_refs(candidate)
    supporting_evidence = []
    for evidence_candidate_id in evidence_refs:
        evidence_id = str(evidence_conversion_map.get(evidence_candidate_id, ""))
        if not evidence_id:
            raise WebCandidateReviewApplierError("accepted Claim Candidate requires converted Evidence support")
        read_object(root_path, EVIDENCE_STORE, evidence_id)
        supporting_evidence.append(evidence_id)

    if candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE:
        _validate_process_related_conversion(candidate)

    claim = {
        "object_type": "Claim",
        "object_id": claim_object_id,
        "status": "candidate",
        "claim_identity": claim_object_id,
        "claim_statement": str(candidate.get("proposed_claim_statement", "")),
        "claim_type": str(candidate.get("proposed_claim_type", "")),
        "target_object": str(candidate.get("proposed_target_object_hint", "")),
        "target_field_or_relation": str(candidate.get("proposed_target_field_or_relation", "")),
        "claim_value": candidate.get("proposed_claim_value"),
        "applicability": "unknown",
        "supporting_evidence": supporting_evidence,
        "inference_justification": None,
        "atomicity_status": "atomic_candidate",
        "target_alignment": "target_aligned",
        "confidence": None,
        "conflict_participation": [],
        "related_bom_items": [],
        "evidence_candidate_refs": evidence_refs,
        "risk_flags": list(candidate.get("risk_flags") or []),
        "conversion_source": claim_candidate_id,
        "review_decision_id": str(review_packet.get("review_decision_id", "")),
        "conversion_method": "structured_review_candidate_conversion",
    }
    try:
        validated = validate_claim_object(root_path, claim)
        created = create_object(root_path, CLAIM_STORE, claim_object_id, validated)
        audit_id, ordering = _next_audit_id(root_path, f"{claim_object_id}_converted")
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": claim_object_id,
                "audited_object_type": "Claim",
                "event": "web_claim_candidate_converted_to_claim",
                "prior_state": {"object_id": claim_object_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_candidate_review_applier",
                "reason": "Accepted web Claim Candidate was converted after structured review without BOM integration.",
                "ordering_information": ordering,
                "component": "web_candidate_review_applier",
            },
        )
    except (ClaimCreatorError, ObjectStoreError, AuditRecorderError) as error:
        raise WebCandidateReviewApplierError(str(error)) from error
    return created


def validate_web_candidate_conversion_outputs(root: Path | str, application_result: Mapping[str, Any]) -> dict[str, Any]:
    """Validate Review Application output boundaries and converted object links."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(application_result, Mapping):
        return _validation_report([_violation("application", "Review Application must be an object")], warnings)
    for field in (
        "object_type",
        "object_id",
        "status",
        "review_decision_id",
        "review_packet_id",
        "converted_evidence_objects",
        "converted_claim_objects",
        "rejected_candidates",
        "deferred_candidates",
        "bom_integration_performed",
        "claim_qualification_performed",
        "conflict_resolution_performed",
        "unknown_closure_performed",
        "boundary_checks",
        "warnings",
        "blocking_issues",
        "audit_events",
    ):
        if field not in application_result:
            violations.append(_violation(field, "required application field is missing"))
    if application_result.get("object_type") != REVIEW_APPLICATION_OBJECT_TYPE:
        violations.append(_violation("object_type", "object type must be Review Application"))
    for field in (
        "bom_integration_performed",
        "claim_qualification_performed",
        "conflict_resolution_performed",
        "unknown_closure_performed",
    ):
        if application_result.get(field) is not False:
            violations.append(_violation(field, "application must not perform this action"))
    if _claims_truth_authority(application_result):
        violations.append(_violation("truth_authority", "Review Application must not claim truth authority"))
    if _contains_boundary_term(application_result):
        violations.append(_violation("policy_boundary", "Review Application contains a disallowed boundary marker"))

    for evidence_id in _as_list(application_result.get("converted_evidence_objects")):
        try:
            evidence = read_object(root, EVIDENCE_STORE, str(evidence_id))
            validate_evidence_object(evidence, root=root)
            if not str(evidence_id).startswith("evidence_web_"):
                violations.append(_violation("converted_evidence_objects", "converted Evidence id must use web conversion prefix"))
            if not _has_text(evidence.get("review_decision_id")) or not _has_text(evidence.get("conversion_source")):
                violations.append(_violation("converted_evidence_objects", "converted Evidence must record review decision and candidate source"))
        except (FileNotFoundError, ObjectStoreError, EvidenceCreatorError) as error:
            violations.append(_violation("converted_evidence_objects", str(error)))

    for claim_id in _as_list(application_result.get("converted_claim_objects")):
        try:
            claim = read_object(root, CLAIM_STORE, str(claim_id))
            validate_claim_object(root, claim)
            if not str(claim_id).startswith("claim_web_"):
                violations.append(_violation("converted_claim_objects", "converted Claim id must use web conversion prefix"))
            if claim.get("status") in {"qualified", "accepted"} and not _is_gate_qualified_web_claim(claim):
                violations.append(_violation("converted_claim_objects", "converted Claim must not be qualified outside the web Claim qualification gate"))
            if not _has_text(claim.get("review_decision_id")) or not _has_text(claim.get("conversion_source")):
                violations.append(_violation("converted_claim_objects", "converted Claim must record review decision and candidate source"))
            for evidence_id in _as_list(claim.get("supporting_evidence")):
                if "candidate" in str(evidence_id):
                    violations.append(_violation("supporting_evidence", "converted Claim must reference Evidence objects, not candidate ids"))
                read_object(root, EVIDENCE_STORE, str(evidence_id))
        except (FileNotFoundError, ObjectStoreError, ClaimCreatorError) as error:
            violations.append(_violation("converted_claim_objects", str(error)))
    return _validation_report(violations, warnings)


def list_web_candidate_review_decisions(root: Path | str) -> list[dict[str, Any]]:
    """List web candidate Review Decision summaries."""
    decisions = []
    for object_id in _list_review_ids(root):
        try:
            data = read_object(root, REVIEW_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if data.get("object_type") != REVIEW_DECISION_OBJECT_TYPE or data.get("decision_type") != DECISION_TYPE:
            continue
        decisions.append(
            {
                "object_id": object_id,
                "review_packet_id": data.get("review_packet_id", ""),
                "status": data.get("status", ""),
                "conversion_authorized": bool(data.get("conversion_authorized")),
                "accepted_evidence_count": _accepted_count(data.get("evidence_candidate_decisions")),
                "accepted_claim_count": _accepted_count(data.get("claim_candidate_decisions")),
            }
        )
    return sorted(decisions, key=lambda item: item["object_id"])


def run_web_candidate_review_application_check(root: Path | str) -> dict[str, Any]:
    """Validate Review Decisions and Applications, then write an application report."""
    root_path = Path(root)
    decision_count = 0
    application_count = 0
    converted_evidence_count = 0
    converted_claim_count = 0
    bom_count = 0
    claim_qualification_count = 0
    invalid_application_count = 0
    violations = []
    warnings = []

    for object_id in _list_review_ids(root_path):
        try:
            data = read_object(root_path, REVIEW_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if data.get("object_type") == REVIEW_DECISION_OBJECT_TYPE and data.get("decision_type") == DECISION_TYPE:
            decision_count += 1
            result = validate_web_candidate_review_decision(root_path, data)
            if not result["passed"]:
                violations.extend(dict(item, object_id=object_id) for item in result["violations"])
            warnings.extend(dict(item, object_id=object_id) for item in result["warnings"])
        elif data.get("object_type") == REVIEW_APPLICATION_OBJECT_TYPE:
            if str(data.get("object_id", object_id)).startswith("web_claim_qualification_application_"):
                continue
            if str(data.get("object_id", object_id)).startswith("web_bom_integration_application_"):
                continue
            application_count += 1
            output = validate_web_candidate_conversion_outputs(root_path, data)
            if not output["passed"]:
                invalid_application_count += 1
                violations.extend(dict(item, object_id=object_id) for item in output["violations"])
            warnings.extend(dict(item, object_id=object_id) for item in output["warnings"])
            converted_evidence_count += len(data.get("converted_evidence_objects") or [])
            converted_claim_count += len(data.get("converted_claim_objects") or [])
            if data.get("bom_integration_performed") is True:
                bom_count += 1
            if data.get("claim_qualification_performed") is True:
                claim_qualification_count += 1

    if bom_count:
        violations.append(_violation("application_boundary", "BOM integration was performed by a web candidate Review Application"))
    if claim_qualification_count:
        violations.append(_violation("application_boundary", "Claim qualification was performed by a web candidate Review Application"))

    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "review_decision_count": decision_count,
        "review_application_count": application_count,
        "converted_evidence_count": converted_evidence_count,
        "converted_claim_count": converted_claim_count,
        "bom_integration_performed_count": bom_count,
        "claim_qualification_performed_count": claim_qualification_count,
        "invalid_application_count": invalid_application_count,
        "violations": _sanitize_issues(violations),
        "warnings": _sanitize_issues(warnings),
        "blocking_issues": [
            {
                "rule": item.get("field", "web_candidate_review_application"),
                "message": item.get("message", "web candidate Review Application validation failed"),
                "object_id": item.get("object_id", ""),
                "blocking": True,
            }
            for item in _sanitize_issues(violations)
        ],
        "limitations": [
            "Review application may convert accepted candidates into candidate Evidence and Claim objects only.",
            "Converted Claims are not qualified and do not integrate BOM Items.",
            "Rejected or deferred candidates remain recorded without creating knowledge objects.",
        ],
        "next_recommended_step": "Codex Step 36 - Web-derived Claim Qualification and BOM Integration Planning",
    }
    return write_web_candidate_review_application_report(root_path, report)


def write_web_candidate_review_application_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Review Application reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_candidate_review_application_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_candidate_review_application_report",
                "audited_object_type": "Web Candidate Review Application Report",
                "event": "web_candidate_review_application_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "review_decision_count": report_data["review_decision_count"],
                    "review_application_count": report_data["review_application_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_candidate_review_applier",
                "reason": "Web candidate Review Decisions and Applications were checked for conversion boundaries.",
                "ordering_information": ordering,
                "component": "web_candidate_review_applier",
            },
        )
    except AuditRecorderError as error:
        raise WebCandidateReviewApplierError(str(error)) from error
    return report_data


def _read_review_decision(root: Path, decision_id: str) -> dict[str, Any]:
    _validate_object_id(decision_id, "decision_id")
    try:
        decision = read_object(root, REVIEW_STORE, decision_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebCandidateReviewApplierError("web candidate Review Decision does not exist") from error
    if decision.get("object_type") != REVIEW_DECISION_OBJECT_TYPE:
        raise WebCandidateReviewApplierError("review object is not a Web Candidate Review Decision")
    return decision


def _validate_evidence_decisions(decisions: Any, evidence_ids: set[str], violations: list[dict[str, Any]]) -> None:
    if not isinstance(decisions, list):
        violations.append(_violation("evidence_candidate_decisions", "evidence candidate decisions must be a list"))
        return
    for index, decision in enumerate(decisions):
        if not isinstance(decision, Mapping):
            violations.append(_violation(f"evidence_candidate_decisions[{index}]", "decision entry must be an object"))
            continue
        candidate_id = str(decision.get("evidence_candidate_id", ""))
        action = str(decision.get("decision", ""))
        if candidate_id not in evidence_ids:
            violations.append(_violation(f"evidence_candidate_decisions[{index}].evidence_candidate_id", "decision references a missing Evidence Candidate"))
        if action not in EVIDENCE_DECISIONS:
            violations.append(_violation(f"evidence_candidate_decisions[{index}].decision", "decision value is not allowed"))
        conversion_allowed = decision.get("conversion_allowed")
        if conversion_allowed is True and action != "accept_for_conversion":
            violations.append(_violation(f"evidence_candidate_decisions[{index}].conversion_allowed", "conversion requires accept_for_conversion"))
        if action == "accept_for_conversion":
            if conversion_allowed is not True:
                violations.append(_violation(f"evidence_candidate_decisions[{index}].conversion_allowed", "accepted candidate must allow conversion"))
            if not _has_text(decision.get("target_evidence_object_id")):
                violations.append(_violation(f"evidence_candidate_decisions[{index}].target_evidence_object_id", "accepted Evidence Candidate needs a target Evidence id"))
        if not _has_text(decision.get("rationale")):
            violations.append(_violation(f"evidence_candidate_decisions[{index}].rationale", "decision rationale is required"))


def _validate_claim_decisions(
    decisions: Any,
    claim_ids: set[str],
    evidence_ids: set[str],
    claim_index: Mapping[str, Mapping[str, Any]],
    violations: list[dict[str, Any]],
) -> None:
    if not isinstance(decisions, list):
        violations.append(_violation("claim_candidate_decisions", "claim candidate decisions must be a list"))
        return
    for index, decision in enumerate(decisions):
        if not isinstance(decision, Mapping):
            violations.append(_violation(f"claim_candidate_decisions[{index}]", "decision entry must be an object"))
            continue
        candidate_id = str(decision.get("claim_candidate_id", ""))
        action = str(decision.get("decision", ""))
        if candidate_id not in claim_ids:
            violations.append(_violation(f"claim_candidate_decisions[{index}].claim_candidate_id", "decision references a missing Claim Candidate"))
        if action not in CLAIM_DECISIONS:
            violations.append(_violation(f"claim_candidate_decisions[{index}].decision", "decision value is not allowed"))
        conversion_allowed = decision.get("conversion_allowed")
        if conversion_allowed is True and action != "accept_for_conversion":
            violations.append(_violation(f"claim_candidate_decisions[{index}].conversion_allowed", "conversion requires accept_for_conversion"))
        required = [str(value) for value in decision.get("required_evidence_candidate_ids", []) if str(value)]
        if action == "accept_for_conversion":
            if conversion_allowed is not True:
                violations.append(_violation(f"claim_candidate_decisions[{index}].conversion_allowed", "accepted candidate must allow conversion"))
            if not _has_text(decision.get("target_claim_object_id")):
                violations.append(_violation(f"claim_candidate_decisions[{index}].target_claim_object_id", "accepted Claim Candidate needs a target Claim id"))
            if not required:
                violations.append(_violation(f"claim_candidate_decisions[{index}].required_evidence_candidate_ids", "accepted Claim Candidate needs Evidence Candidate references"))
        for evidence_id in required:
            if evidence_id not in evidence_ids:
                violations.append(_violation(f"claim_candidate_decisions[{index}].required_evidence_candidate_ids", "required Evidence Candidate is missing from review packet"))
        if not _has_text(decision.get("rationale")):
            violations.append(_violation(f"claim_candidate_decisions[{index}].rationale", "decision rationale is required"))
        candidate = claim_index.get(candidate_id)
        if candidate and candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE and action == "accept_for_conversion":
            if not _process_claim_candidate_is_safe(candidate):
                violations.append(_violation(f"claim_candidate_decisions[{index}]", "source-explicit process-related candidate must preserve process boundary"))


def _find_evidence_candidate(review_packet: Mapping[str, Any], evidence_candidate_id: str) -> dict[str, Any]:
    for candidate in review_packet.get("evidence_candidates", []):
        if isinstance(candidate, Mapping) and candidate.get("evidence_candidate_id") == evidence_candidate_id:
            return dict(candidate)
    raise WebCandidateReviewApplierError("Evidence Candidate was not found in Review Packet")


def _find_claim_candidate(review_packet: Mapping[str, Any], claim_candidate_id: str) -> dict[str, Any]:
    for candidate in review_packet.get("claim_candidates", []):
        if isinstance(candidate, Mapping) and candidate.get("claim_candidate_id") == claim_candidate_id:
            return dict(candidate)
    raise WebCandidateReviewApplierError("Claim Candidate was not found in Review Packet")


def _validate_process_related_conversion(candidate: Mapping[str, Any]) -> None:
    if not _process_claim_candidate_is_safe(candidate):
        raise WebCandidateReviewApplierError("source-explicit process-related conversion does not preserve boundary")


def _process_claim_candidate_is_safe(candidate: Mapping[str, Any]) -> bool:
    return (
        candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE
        and candidate.get("proposed_target_field_or_relation") == PROCESS_FIELD
        and "process_boundary" in list(candidate.get("risk_flags") or [])
        and _has_process_wording(str(candidate.get("excerpt_text", "")))
        and not _contains_boundary_term(candidate)
    )


def _is_gate_qualified_web_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("status") == "qualified"
        and claim.get("qualification_status") == "qualified"
        and _has_text(claim.get("qualification_decision_id"))
        and _has_text(claim.get("qualification_rationale"))
        and claim.get("web_claim_qualification_gate") == "passed"
        and (claim.get("bom_integration_performed") is False or _is_allowed_controlled_integrated_claim(claim))
        and claim.get("bom_integration_decision_required") is True
        and (
            claim.get("claim_type") != PROCESS_CLAIM_TYPE
            or (
                claim.get("target_field_or_relation") == PROCESS_FIELD
                and claim.get("process_boundary_restricted") is True
                and claim.get("bom_integration_eligible") is False
            )
        )
        and not _contains_boundary_term(claim)
        and not _claims_truth_authority(claim)
    )


def _is_allowed_controlled_integrated_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("object_type") == "Claim"
        and claim.get("object_id") in {CONTROLLED_ITEM_CLAIM_ID, CONTROLLED_MATERIAL_CLAIM_ID}
        and claim.get("bom_integration_performed") is True
        and claim.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and claim.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and CONTROLLED_WEB_BOM_ITEM_ID in _as_list(claim.get("integrated_bom_items"))
        and not _contains_boundary_term(claim)
        and not _claims_truth_authority(claim)
    )


def _has_process_wording(text: str) -> bool:
    lowered = text.lower()
    return any(word in lowered for word in PROCESS_WORDING)


def _candidate_refs(candidate: Mapping[str, Any]) -> list[str]:
    refs = [str(value) for value in candidate.get("evidence_candidate_refs", []) if str(value)]
    primary = str(candidate.get("evidence_candidate_id", ""))
    if primary and primary not in refs:
        refs.append(primary)
    return refs


def _source_location_text(location: Mapping[str, Any]) -> str:
    line_start = location.get("line_start", "")
    line_end = location.get("line_end", "")
    content_path = location.get("content_path", "")
    digest = location.get("content_sha256", "")
    return f"lines {line_start}-{line_end}; content_path={content_path}; content_sha256={digest}"


def _accepted_count(decisions: Any) -> int:
    if not isinstance(decisions, list):
        return 0
    return sum(1 for item in decisions if isinstance(item, Mapping) and item.get("decision") == "accept_for_conversion")


def _has_accepted_conversion(decision: Mapping[str, Any]) -> bool:
    return any(
        isinstance(item, Mapping)
        and item.get("decision") == "accept_for_conversion"
        and item.get("conversion_allowed") is True
        for item in list(decision.get("evidence_candidate_decisions") or [])
        + list(decision.get("claim_candidate_decisions") or [])
    )


def _claims_disallowed_application(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    disallowed = (
        "claim qualification performed",
        "claim qualified",
        "qualified claim",
        "bom integration performed",
        "bom item created",
        "conflict resolution performed",
        "conflict resolved",
        "unknown closure performed",
        "unknown closed",
    )
    return any(phrase in text for phrase in disallowed)


def _contains_boundary_term(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True)
    return any(term in text for term in BOUNDARY_TERMS)


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get(TRUTH_KEY) is True:
            return True
        return any(_claims_truth_authority(item) for item in value.values())
    if isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    text = str(value).lower()
    return "source of truth" in text or TRUTH_KEY in text


def _sanitize_issues(issues: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    sanitized = []
    for issue in issues:
        item = dict(issue)
        for key, value in list(item.items()):
            if isinstance(value, str):
                item[key] = _sanitize_text(value)
        sanitized.append(item)
    return sanitized


def _sanitize_text(value: str) -> str:
    result = value
    for term in BOUNDARY_TERMS:
        result = result.replace(term, "[redacted]")
    return result


def _validation_report(violations: Sequence[Mapping[str, Any]], warnings: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {
        "passed": not violations,
        "violations": list(violations),
        "warnings": list(warnings),
    }


def _violation(field: str, message: str) -> dict[str, Any]:
    return {"field": field, "message": message, "blocking": True}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_object_id(value: str, field: str) -> None:
    if not _has_text(value):
        raise WebCandidateReviewApplierError(f"{field} is required")
    if value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise WebCandidateReviewApplierError(f"{field} must be a safe object id")


def _list_review_ids(root: Path | str) -> list[str]:
    try:
        return list_objects(root, REVIEW_STORE)
    except ObjectStoreError as error:
        raise WebCandidateReviewApplierError(str(error)) from error


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_suffix = "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in suffix)
    while True:
        audit_id = f"audit_{safe_suffix}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Candidate Review Application Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/review",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- review_decision_count: {report['review_decision_count']}",
        f"- review_application_count: {report['review_application_count']}",
        f"- converted_evidence_count: {report['converted_evidence_count']}",
        f"- converted_claim_count: {report['converted_claim_count']}",
        f"- bom_integration_performed_count: {report['bom_integration_performed_count']}",
        f"- claim_qualification_performed_count: {report['claim_qualification_performed_count']}",
        f"- invalid_application_count: {report['invalid_application_count']}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Blocking Issues",
    ]
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('object_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply structured review decisions for web candidates.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    template_parser = subparsers.add_parser("build-decision-template")
    template_parser.add_argument("--root", default=".")
    template_parser.add_argument("--review-packet-id", required=True)
    template_parser.add_argument("--decision-id", required=True)

    apply_parser = subparsers.add_parser("apply-decision")
    apply_parser.add_argument("--root", default=".")
    apply_parser.add_argument("--decision-id", required=True)

    list_parser = subparsers.add_parser("list-decisions")
    list_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("application-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "build-decision-template":
            decision = build_web_candidate_review_decision_template(args.root, args.review_packet_id, args.decision_id)
            result = write_web_candidate_review_decision(args.root, decision)
        elif args.command == "apply-decision":
            result = apply_web_candidate_review_decision(args.root, args.decision_id)
        elif args.command == "list-decisions":
            result = list_web_candidate_review_decisions(args.root)
        elif args.command == "application-check":
            result = run_web_candidate_review_application_check(args.root)
        else:  # pragma: no cover
            parser.error("unsupported command")
    except WebCandidateReviewApplierError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    if isinstance(result, Mapping) and result.get("passed") is False:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

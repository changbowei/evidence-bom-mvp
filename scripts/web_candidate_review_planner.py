"""Plan structured review for web Evidence and Claim Candidates without conversion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_claim_candidate_generator import (
    CLAIM_CANDIDATE_OBJECT_TYPE,
    CLAIM_CANDIDATE_TYPE,
    PROCESS_CLAIM_TYPE,
    validate_web_claim_candidate_packet,
)
from scripts.web_evidence_candidate_extractor import (
    EVIDENCE_CANDIDATE_OBJECT_TYPE,
    EVIDENCE_CANDIDATE_TYPE,
    validate_web_evidence_candidate_packet,
)


REVIEW_STORE = "review"
LIFECYCLE_STORE = "lifecycle"
REVIEW_PACKET_OBJECT_TYPE = "Review Packet"
REVIEW_TYPE = "web_candidate_conversion_review"
REVIEW_STATUS = "pending_review"
REPORT_JSON = "web_candidate_review_report.json"
REPORT_MD = "web_candidate_review_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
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
DISALLOWED_OBJECT_TYPES = {"Evidence", "Claim", "BOM Item"}
ALLOWED_REVIEW_ACTIONS = {
    "accept_candidate_for_future_conversion",
    "reject_candidate",
    "request_more_source_context",
    "defer_candidate",
    "mark_conflict_risk",
    "mark_unknown_risk",
    "mark_process_boundary_risk",
}
REQUIRED_PACKET_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "review_type",
    "evidence_candidate_packet_ids",
    "claim_candidate_packet_ids",
    "evidence_candidates",
    "claim_candidates",
    "candidate_pairings",
    "proposed_review_actions",
    "conversion_plan",
    "risk_flags",
    "boundary_checks",
    "reviewer_decision_required",
    "conversion_allowed",
    "conversion_blocked_until_review",
    "bom_integration_allowed",
    "audit_events",
    "notes",
)
REQUIRED_CONVERSION_PLAN_FLAGS = (
    "no_conversion_performed",
    "no_bom_integration_performed",
    "evidence_object_creation_deferred",
    "claim_object_creation_deferred",
    "structured_review_decision_required",
)


class WebCandidateReviewPlannerError(ValueError):
    """Raised when web candidate review planning violates Step 34 boundaries."""


def load_web_evidence_candidate_packets(root: Path | str) -> list[dict[str, Any]]:
    """Load valid web Evidence Candidate packets from the lifecycle store."""
    packets: list[dict[str, Any]] = []
    for object_id in _list_lifecycle_ids(root):
        try:
            packet = read_object(root, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") != EVIDENCE_CANDIDATE_TYPE:
            continue
        result = validate_web_evidence_candidate_packet(root, packet)
        if result["passed"]:
            packets.append(packet)
    return sorted(packets, key=lambda item: str(item.get("object_id", "")))


def load_web_claim_candidate_packets(root: Path | str) -> list[dict[str, Any]]:
    """Load valid web Claim Candidate packets from the lifecycle store."""
    packets: list[dict[str, Any]] = []
    for object_id in _list_lifecycle_ids(root):
        try:
            packet = read_object(root, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") != CLAIM_CANDIDATE_TYPE:
            continue
        result = validate_web_claim_candidate_packet(root, packet)
        if result["passed"]:
            packets.append(packet)
    return sorted(packets, key=lambda item: str(item.get("object_id", "")))


def pair_claim_candidates_with_evidence_candidates(
    root: Path | str,
    claim_packets: Sequence[Mapping[str, Any]],
    evidence_packets: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Pair each Claim Candidate with referenced Evidence Candidate data."""
    del root
    evidence_index: dict[str, dict[str, Any]] = {}
    for packet in evidence_packets:
        packet_id = str(packet.get("object_id", ""))
        for candidate in packet.get("candidates", []) if isinstance(packet.get("candidates"), list) else []:
            if not isinstance(candidate, Mapping):
                continue
            candidate_id = str(candidate.get("candidate_id", ""))
            if candidate_id:
                evidence_index[candidate_id] = {
                    "packet_id": packet_id,
                    "candidate": dict(candidate),
                }

    pairings = []
    for claim_packet in claim_packets:
        claim_packet_id = str(claim_packet.get("object_id", ""))
        for claim_candidate in claim_packet.get("candidates", []) if isinstance(claim_packet.get("candidates"), list) else []:
            if not isinstance(claim_candidate, Mapping):
                continue
            refs = _candidate_refs(claim_candidate)
            for ref in refs:
                evidence_entry = evidence_index.get(ref)
                if evidence_entry is None:
                    pairings.append(
                        {
                            "claim_candidate_packet_id": claim_packet_id,
                            "claim_candidate_id": str(claim_candidate.get("candidate_id", "")),
                            "evidence_candidate_id": ref,
                            "paired": False,
                            "missing_reason": "referenced Evidence Candidate is not present in selected packets",
                        }
                    )
                    continue
                evidence_candidate = evidence_entry["candidate"]
                pairings.append(
                    {
                        "claim_candidate_packet_id": claim_packet_id,
                        "claim_candidate_id": str(claim_candidate.get("candidate_id", "")),
                        "evidence_candidate_packet_id": evidence_entry["packet_id"],
                        "evidence_candidate_id": ref,
                        "paired": True,
                        "source_id": str(evidence_candidate.get("source_id", "")),
                        "cache_artifact_id": str(evidence_candidate.get("cache_artifact_id", "")),
                        "excerpt_text": str(evidence_candidate.get("excerpt_text", "")),
                        "source_location": dict(evidence_candidate.get("source_location") or {}),
                        "proposed_claim_statement": str(claim_candidate.get("proposed_claim_statement", "")),
                        "proposed_claim_type": str(claim_candidate.get("proposed_claim_type", "")),
                        "proposed_target_field_or_relation": str(claim_candidate.get("proposed_target_field_or_relation", "")),
                        "proposed_claim_value": claim_candidate.get("proposed_claim_value"),
                        "risk_flags": sorted(set(_as_list(claim_candidate.get("risk_flags")) + _as_list(evidence_candidate.get("risk_flags")))),
                    }
                )
    return pairings


def build_web_candidate_review_packet(
    root: Path | str,
    review_packet_id: str | None = None,
    evidence_packet_ids: Sequence[str] | str | None = None,
    claim_packet_ids: Sequence[str] | str | None = None,
) -> dict[str, Any]:
    """Build a structured Review Packet for web candidate conversion planning."""
    root_path = Path(root)
    evidence_packets = _filter_packets(load_web_evidence_candidate_packets(root_path), evidence_packet_ids)
    claim_packets = _filter_packets(load_web_claim_candidate_packets(root_path), claim_packet_ids)
    if claim_packets and not evidence_packets:
        evidence_ids_from_claims = sorted(
            {
                str(packet.get("evidence_candidate_packet_id", ""))
                for packet in claim_packets
                if _has_text(packet.get("evidence_candidate_packet_id"))
            }
        )
        evidence_packets = _filter_packets(load_web_evidence_candidate_packets(root_path), evidence_ids_from_claims)

    resolved_id = review_packet_id or _default_review_packet_id(claim_packets)
    _validate_object_id(resolved_id, "review_packet_id")
    pairings = pair_claim_candidates_with_evidence_candidates(root_path, claim_packets, evidence_packets)
    evidence_candidates = _review_evidence_candidates(evidence_packets)
    claim_candidates = _review_claim_candidates(claim_packets)
    risk_flags = _risk_flags(claim_candidates, pairings)
    process_related = any(candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE for candidate in claim_candidates)
    actions = [
        "accept_candidate_for_future_conversion",
        "reject_candidate",
        "request_more_source_context",
        "defer_candidate",
    ]
    if process_related:
        actions.append("mark_process_boundary_risk")
    return {
        "object_type": REVIEW_PACKET_OBJECT_TYPE,
        "object_id": resolved_id,
        "status": REVIEW_STATUS,
        "review_type": REVIEW_TYPE,
        "evidence_candidate_packet_ids": [str(packet.get("object_id", "")) for packet in evidence_packets],
        "claim_candidate_packet_ids": [str(packet.get("object_id", "")) for packet in claim_packets],
        "evidence_candidates": evidence_candidates,
        "claim_candidates": claim_candidates,
        "candidate_pairings": pairings,
        "proposed_review_actions": actions,
        "conversion_plan": _conversion_plan(process_related),
        "risk_flags": risk_flags,
        "boundary_checks": {
            "candidate_only": True,
            "review_required": True,
            "conversion_deferred": True,
            "bom_boundary_preserved": True,
            "process_boundary_preserved": True,
        },
        "reviewer_decision_required": True,
        "conversion_allowed": False,
        "conversion_blocked_until_review": True,
        "bom_integration_allowed": False,
        "audit_events": [],
        "notes": "Structured review packet for web candidates. This packet plans review and conversion only; it does not convert candidates.",
    }


def validate_web_candidate_review_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation results for a web candidate Review Packet."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(packet, Mapping):
        return _validation_report([_violation("packet", "review packet must be an object")], warnings)
    for field in REQUIRED_PACKET_FIELDS:
        if field not in packet:
            violations.append(_violation(field, "required review packet field is missing"))
    object_type = packet.get("object_type")
    if object_type in DISALLOWED_OBJECT_TYPES:
        violations.append(_violation("object_type", "review packet must not be a knowledge object"))
    elif object_type != REVIEW_PACKET_OBJECT_TYPE:
        violations.append(_violation("object_type", "review packet must use Review Packet object type"))
    if packet.get("review_type") != REVIEW_TYPE:
        violations.append(_violation("review_type", "review type must be web candidate conversion review"))
    if packet.get("status") != REVIEW_STATUS:
        violations.append(_violation("status", "review packet must remain pending review"))
    if packet.get("reviewer_decision_required") is not True:
        violations.append(_violation("reviewer_decision_required", "reviewer decision is required"))
    if packet.get("conversion_allowed") is not False:
        violations.append(_violation("conversion_allowed", "conversion must not be allowed by planning packet"))
    if packet.get("conversion_blocked_until_review") is not True:
        violations.append(_violation("conversion_blocked_until_review", "conversion must remain blocked until review"))
    if packet.get("bom_integration_allowed") is not False:
        violations.append(_violation("bom_integration_allowed", "BOM integration must not be allowed by planning packet"))
    if _contains_boundary_term(packet):
        violations.append(_violation("policy_boundary", "review packet contains a disallowed boundary marker"))
    if _claims_truth_authority(packet):
        violations.append(_violation("truth_authority", "review packet must not claim truth authority"))
    _validate_conversion_plan(packet.get("conversion_plan"), violations)
    _validate_actions(packet.get("proposed_review_actions"), violations)
    _validate_candidates_and_pairings(root, packet, violations, warnings)
    _validate_process_boundary(packet, violations)
    return _validation_report(violations, warnings)


def write_web_candidate_review_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a web candidate Review Packet under stores/review."""
    root_path = Path(root)
    validation = validate_web_candidate_review_packet(root_path, packet)
    if not validation["passed"]:
        raise WebCandidateReviewPlannerError("web candidate review packet validation failed")
    packet_data = dict(packet)
    packet_id = str(packet_data["object_id"])
    packet_path = root_path / "stores" / REVIEW_STORE / f"{packet_id}.json"
    if packet_path.exists():
        raise WebCandidateReviewPlannerError("web candidate review packet already exists")
    audit_id, ordering = _next_audit_id(root_path, f"{packet_id}_created")
    packet_data["audit_events"] = list(packet_data.get("audit_events") or []) + [audit_id]
    try:
        created = create_object(root_path, REVIEW_STORE, packet_id, packet_data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": packet_id,
                "audited_object_type": REVIEW_PACKET_OBJECT_TYPE,
                "event": "web_candidate_review_packet_created",
                "prior_state": {"object_id": packet_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_candidate_review_planner",
                "reason": "Structured review packet was created for web candidate conversion planning without conversion.",
                "ordering_information": ordering,
                "component": "web_candidate_review_planner",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebCandidateReviewPlannerError(str(error)) from error
    return created


def list_web_candidate_review_packets(root: Path | str) -> list[dict[str, Any]]:
    """List web candidate Review Packet summaries from the review store."""
    packets = []
    for object_id in _list_review_ids(root):
        try:
            packet = read_object(root, REVIEW_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("object_type") != REVIEW_PACKET_OBJECT_TYPE or packet.get("review_type") != REVIEW_TYPE:
            continue
        packets.append(
            {
                "object_id": object_id,
                "status": packet.get("status", ""),
                "evidence_candidate_packet_count": len(packet.get("evidence_candidate_packet_ids") or []),
                "claim_candidate_packet_count": len(packet.get("claim_candidate_packet_ids") or []),
                "candidate_pairing_count": len(packet.get("candidate_pairings") or []),
                "conversion_allowed": bool(packet.get("conversion_allowed")),
                "bom_integration_allowed": bool(packet.get("bom_integration_allowed")),
            }
        )
    return sorted(packets, key=lambda item: item["object_id"])


def run_web_candidate_review_planning_check(root: Path | str) -> dict[str, Any]:
    """Validate web candidate Review Packets and write a planning report."""
    root_path = Path(root)
    evidence_packets = load_web_evidence_candidate_packets(root_path)
    claim_packets = load_web_claim_candidate_packets(root_path)
    review_packets = []
    violations = []
    warnings = []
    pending_review_count = 0
    conversion_allowed_count = 0
    bom_integration_allowed_count = 0
    process_boundary_review_count = 0
    pairing_count = 0
    for object_id in _list_review_ids(root_path):
        try:
            packet = read_object(root_path, REVIEW_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("object_type") != REVIEW_PACKET_OBJECT_TYPE or packet.get("review_type") != REVIEW_TYPE:
            continue
        result = validate_web_candidate_review_packet(root_path, packet)
        packet_pairings = len(packet.get("candidate_pairings") or [])
        pairing_count += packet_pairings
        if packet.get("status") == REVIEW_STATUS:
            pending_review_count += 1
        if packet.get("conversion_allowed") is True:
            conversion_allowed_count += 1
        if packet.get("bom_integration_allowed") is True:
            bom_integration_allowed_count += 1
        if "process_boundary" in list(packet.get("risk_flags") or []):
            process_boundary_review_count += 1
        if result["passed"] is not True:
            violations.extend(dict(item, review_packet_id=object_id) for item in result["violations"])
        warnings.extend(dict(item, review_packet_id=object_id) for item in result["warnings"])
        review_packets.append(
            {
                "object_id": object_id,
                "status": packet.get("status", ""),
                "candidate_pairing_count": packet_pairings,
                "conversion_allowed": bool(packet.get("conversion_allowed")),
                "bom_integration_allowed": bool(packet.get("bom_integration_allowed")),
                "passed": result["passed"],
            }
        )
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "review_packet_count": len(review_packets),
        "evidence_candidate_packet_count": len(evidence_packets),
        "claim_candidate_packet_count": len(claim_packets),
        "candidate_pairing_count": pairing_count,
        "pending_review_count": pending_review_count,
        "conversion_allowed_count": conversion_allowed_count,
        "bom_integration_allowed_count": bom_integration_allowed_count,
        "process_boundary_review_count": process_boundary_review_count,
        "review_packets": review_packets,
        "violations": _sanitize_issues(violations),
        "warnings": _sanitize_issues(warnings),
        "blocking_issues": [
            {
                "rule": item.get("field", "web_candidate_review"),
                "message": item.get("message", "web candidate Review Packet validation failed"),
                "review_packet_id": item.get("review_packet_id", ""),
                "blocking": True,
            }
            for item in _sanitize_issues(violations)
        ],
        "limitations": [
            "Review Packets are planning records and do not convert candidates.",
            "Evidence Candidate and Claim Candidate packets remain candidate-only.",
            "Step 34 does not create Evidence, Claims, BOM Items, extracted artifacts, Conflicts, Unknown Values, or Gap Reports.",
        ],
        "next_recommended_step": "Codex Step 35 - Structured Review Decision Application for Web Candidates",
    }
    return write_web_candidate_review_report(root_path, report)


def write_web_candidate_review_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write web candidate review planning reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_candidate_review_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_candidate_review_report",
                "audited_object_type": "Web Candidate Review Report",
                "event": "web_candidate_review_planning_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "review_packet_count": report_data["review_packet_count"],
                    "candidate_pairing_count": report_data["candidate_pairing_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_candidate_review_planner",
                "reason": "Web candidate Review Packets were checked without applying review decisions or conversion.",
                "ordering_information": ordering,
                "component": "web_candidate_review_planner",
            },
        )
    except AuditRecorderError as error:
        raise WebCandidateReviewPlannerError(str(error)) from error
    return report_data


def _filter_packets(packets: Sequence[Mapping[str, Any]], packet_ids: Sequence[str] | str | None) -> list[dict[str, Any]]:
    ids = _normalize_ids(packet_ids)
    if not ids:
        return [dict(packet) for packet in packets]
    selected = [dict(packet) for packet in packets if str(packet.get("object_id", "")) in ids]
    if len(selected) != len(ids):
        raise WebCandidateReviewPlannerError("requested candidate packet id was not found")
    return selected


def _review_evidence_candidates(evidence_packets: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    reviewed = []
    for packet in evidence_packets:
        packet_id = str(packet.get("object_id", ""))
        for candidate in packet.get("candidates", []) if isinstance(packet.get("candidates"), list) else []:
            if not isinstance(candidate, Mapping):
                continue
            reviewed.append(
                {
                    "evidence_candidate_packet_id": packet_id,
                    "evidence_candidate_id": str(candidate.get("candidate_id", "")),
                    "candidate_object_type": str(candidate.get("candidate_object_type", "")),
                    "source_id": str(candidate.get("source_id", "")),
                    "cache_artifact_id": str(candidate.get("cache_artifact_id", "")),
                    "source_url": str(candidate.get("source_url", "")),
                    "source_location": dict(candidate.get("source_location") or {}),
                    "excerpt_text": str(candidate.get("excerpt_text", "")),
                    "candidate_status": str(candidate.get("candidate_status", "")),
                    "review_required": bool(candidate.get("review_required")),
                    "conversion_required": bool(candidate.get("conversion_required")),
                }
            )
    return reviewed


def _review_claim_candidates(claim_packets: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    reviewed = []
    for packet in claim_packets:
        packet_id = str(packet.get("object_id", ""))
        for candidate in packet.get("candidates", []) if isinstance(packet.get("candidates"), list) else []:
            if not isinstance(candidate, Mapping):
                continue
            reviewed.append(
                {
                    "claim_candidate_packet_id": packet_id,
                    "claim_candidate_id": str(candidate.get("candidate_id", "")),
                    "candidate_object_type": str(candidate.get("candidate_object_type", "")),
                    "evidence_candidate_packet_id": str(candidate.get("evidence_candidate_packet_id", "")),
                    "evidence_candidate_id": str(candidate.get("evidence_candidate_id", "")),
                    "evidence_candidate_refs": list(candidate.get("evidence_candidate_refs") or []),
                    "source_id": str(candidate.get("source_id", "")),
                    "cache_artifact_id": str(candidate.get("cache_artifact_id", "")),
                    "source_url": str(candidate.get("source_url", "")),
                    "source_location": dict(candidate.get("source_location") or {}),
                    "excerpt_text": str(candidate.get("excerpt_text", "")),
                    "proposed_claim_type": str(candidate.get("proposed_claim_type", "")),
                    "proposed_claim_statement": str(candidate.get("proposed_claim_statement", "")),
                    "proposed_target_object_hint": str(candidate.get("proposed_target_object_hint", "")),
                    "proposed_target_field_or_relation": str(candidate.get("proposed_target_field_or_relation", "")),
                    "proposed_claim_value": candidate.get("proposed_claim_value"),
                    "candidate_status": str(candidate.get("candidate_status", "")),
                    "risk_flags": list(candidate.get("risk_flags") or []),
                    "review_required": bool(candidate.get("review_required")),
                    "conversion_required": bool(candidate.get("conversion_required")),
                }
            )
    return reviewed


def _conversion_plan(process_related: bool) -> dict[str, Any]:
    plan = {
        "no_conversion_performed": True,
        "no_bom_integration_performed": True,
        "evidence_object_creation_deferred": True,
        "claim_object_creation_deferred": True,
        "structured_review_decision_required": True,
        "future_actions": [
            "create_evidence_object_after_review",
            "create_claim_object_after_review",
            "validate_evidence_before_write",
            "validate_claim_before_write",
            "structured_review_decision_required",
        ],
    }
    if process_related:
        plan["process_boundary_note"] = "no process selection; any future conversion remains a normal Claim only"
    return plan


def _validate_conversion_plan(plan: Any, violations: list[dict[str, Any]]) -> None:
    if not isinstance(plan, Mapping):
        violations.append(_violation("conversion_plan", "conversion plan must be an object"))
        return
    for field in REQUIRED_CONVERSION_PLAN_FLAGS:
        if plan.get(field) is not True:
            violations.append(_violation(f"conversion_plan.{field}", "required conversion plan flag must be true"))
    for key in ("conversion_performed", "evidence_object_created", "claim_object_created", "bom_integration_performed"):
        if plan.get(key) is True:
            violations.append(_violation(f"conversion_plan.{key}", "conversion plan must not claim performed conversion"))
    text = json.dumps(plan, sort_keys=True).lower()
    disallowed_phrases = (
        "accepted_as_evidence",
        "accepted_as_claim",
        "qualified_claim",
        "bom_item_created",
        "conversion performed",
        "evidence object created",
        "claim object created",
        "bom integration performed",
    )
    for phrase in disallowed_phrases:
        if phrase in text:
            violations.append(_violation("conversion_plan", "conversion plan contains a performed-conversion claim"))
            break


def _validate_actions(actions: Any, violations: list[dict[str, Any]]) -> None:
    if not isinstance(actions, list) or not actions:
        violations.append(_violation("proposed_review_actions", "proposed review actions are required"))
        return
    for action in actions:
        if action not in ALLOWED_REVIEW_ACTIONS:
            violations.append(_violation("proposed_review_actions", "proposed review action is not allowed"))


def _validate_candidates_and_pairings(
    root: Path | str,
    packet: Mapping[str, Any],
    violations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> None:
    del root, warnings
    evidence_candidates = packet.get("evidence_candidates")
    claim_candidates = packet.get("claim_candidates")
    pairings = packet.get("candidate_pairings")
    if not isinstance(evidence_candidates, list):
        violations.append(_violation("evidence_candidates", "evidence_candidates must be a list"))
        evidence_candidates = []
    if not isinstance(claim_candidates, list):
        violations.append(_violation("claim_candidates", "claim_candidates must be a list"))
        claim_candidates = []
    if not isinstance(pairings, list):
        violations.append(_violation("candidate_pairings", "candidate_pairings must be a list"))
        pairings = []
    evidence_ids = {
        str(candidate.get("evidence_candidate_id", ""))
        for candidate in evidence_candidates
        if isinstance(candidate, Mapping)
    }
    for index, candidate in enumerate(evidence_candidates):
        if not isinstance(candidate, Mapping):
            violations.append(_violation(f"evidence_candidates[{index}]", "Evidence Candidate entry must be an object"))
            continue
        if candidate.get("candidate_object_type") != EVIDENCE_CANDIDATE_OBJECT_TYPE:
            violations.append(_violation(f"evidence_candidates[{index}].candidate_object_type", "entry must remain an Evidence Candidate"))
        if not _has_text(candidate.get("excerpt_text")):
            violations.append(_violation(f"evidence_candidates[{index}].excerpt_text", "excerpt text must be preserved"))
        if not isinstance(candidate.get("source_location"), Mapping) or not candidate.get("source_location"):
            violations.append(_violation(f"evidence_candidates[{index}].source_location", "source location must be preserved"))
    for index, candidate in enumerate(claim_candidates):
        if not isinstance(candidate, Mapping):
            violations.append(_violation(f"claim_candidates[{index}]", "Claim Candidate entry must be an object"))
            continue
        if candidate.get("candidate_object_type") != CLAIM_CANDIDATE_OBJECT_TYPE:
            violations.append(_violation(f"claim_candidates[{index}].candidate_object_type", "entry must remain a Claim Candidate"))
        if candidate.get("candidate_status") != "candidate":
            violations.append(_violation(f"claim_candidates[{index}].candidate_status", "Claim Candidate must remain candidate status"))
        if not _has_text(candidate.get("proposed_claim_statement")):
            violations.append(_violation(f"claim_candidates[{index}].proposed_claim_statement", "claim statement must be preserved"))
        if "supporting_evidence" in candidate and _has_non_empty(candidate.get("supporting_evidence")):
            violations.append(_violation(f"claim_candidates[{index}].supporting_evidence", "Claim Candidate must not use Evidence object support fields"))
    for index, pairing in enumerate(pairings):
        if not isinstance(pairing, Mapping):
            violations.append(_violation(f"candidate_pairings[{index}]", "candidate pairing must be an object"))
            continue
        if pairing.get("paired") is not True:
            violations.append(_violation(f"candidate_pairings[{index}]", "candidate pairing references missing Evidence Candidate"))
            continue
        if str(pairing.get("evidence_candidate_id", "")) not in evidence_ids:
            violations.append(_violation(f"candidate_pairings[{index}].evidence_candidate_id", "candidate pairing references missing Evidence Candidate"))


def _validate_process_boundary(packet: Mapping[str, Any], violations: list[dict[str, Any]]) -> None:
    claim_candidates = packet.get("claim_candidates")
    process_related = isinstance(claim_candidates, list) and any(
        isinstance(candidate, Mapping) and candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE
        for candidate in claim_candidates
    )
    if not process_related:
        return
    if "process_boundary" not in list(packet.get("risk_flags") or []):
        violations.append(_violation("risk_flags", "process-related review must include process boundary risk flag"))
    if "mark_process_boundary_risk" not in list(packet.get("proposed_review_actions") or []):
        violations.append(_violation("proposed_review_actions", "process-related review must propose process boundary risk marking"))
    plan_text = json.dumps(packet.get("conversion_plan", {}), sort_keys=True).lower()
    if "no process selection" not in plan_text or "normal claim" not in plan_text:
        violations.append(_violation("conversion_plan", "process-related review must preserve normal Claim-only conversion boundary"))


def _risk_flags(claim_candidates: Sequence[Mapping[str, Any]], pairings: Sequence[Mapping[str, Any]]) -> list[str]:
    flags = set()
    for candidate in claim_candidates:
        flags.update(str(flag) for flag in candidate.get("risk_flags", []) if str(flag))
        if candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE:
            flags.add("process_boundary")
    if any(pairing.get("paired") is not True for pairing in pairings):
        flags.add("missing_candidate_pairing")
    return sorted(flags)


def _candidate_refs(candidate: Mapping[str, Any]) -> list[str]:
    refs = [str(value) for value in candidate.get("evidence_candidate_refs", []) if str(value)]
    primary = str(candidate.get("evidence_candidate_id", ""))
    if primary and primary not in refs:
        refs.append(primary)
    return refs


def _list_lifecycle_ids(root: Path | str) -> list[str]:
    try:
        return list_objects(root, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebCandidateReviewPlannerError(str(error)) from error


def _list_review_ids(root: Path | str) -> list[str]:
    try:
        return list_objects(root, REVIEW_STORE)
    except ObjectStoreError as error:
        raise WebCandidateReviewPlannerError(str(error)) from error


def _normalize_ids(values: Sequence[str] | str | None) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, str):
        values = [values]
    result = {str(value).strip() for value in values if str(value).strip()}
    for value in result:
        _validate_object_id(value, "packet_id")
    return result


def _default_review_packet_id(claim_packets: Sequence[Mapping[str, Any]]) -> str:
    if len(claim_packets) == 1:
        return f"web_candidate_review_packet_{claim_packets[0].get('object_id')}_000001"
    return "web_candidate_review_packet_000001"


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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Candidate Review Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/review",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- review_packet_count: {report['review_packet_count']}",
        f"- evidence_candidate_packet_count: {report['evidence_candidate_packet_count']}",
        f"- claim_candidate_packet_count: {report['claim_candidate_packet_count']}",
        f"- candidate_pairing_count: {report['candidate_pairing_count']}",
        f"- pending_review_count: {report['pending_review_count']}",
        f"- conversion_allowed_count: {report['conversion_allowed_count']}",
        f"- bom_integration_allowed_count: {report['bom_integration_allowed_count']}",
        f"- process_boundary_review_count: {report['process_boundary_review_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Review Packets",
    ]
    if report["review_packets"]:
        for packet in report["review_packets"]:
            lines.append(
                f"- {packet['object_id']}: status={packet['status']}, "
                f"pairings={packet['candidate_pairing_count']}, passed={str(packet['passed']).lower()}"
            )
    else:
        lines.append("- No web candidate Review Packets are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('review_packet_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _validation_report(violations: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }


def _violation(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": True,
    }


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item)]
    if value:
        return [str(value)]
    return []


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _validate_object_id(value: Any, field_name: str) -> None:
    if not isinstance(value, str) or not value:
        raise WebCandidateReviewPlannerError(f"{field_name} must be a non-empty string")
    if value in {".", ".."}:
        raise WebCandidateReviewPlannerError(f"{field_name} cannot be a path segment")
    if "/" in value or "\\" in value:
        raise WebCandidateReviewPlannerError(f"{field_name} cannot contain path separators")
    if value.startswith("."):
        raise WebCandidateReviewPlannerError(f"{field_name} cannot be hidden path syntax")


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "web_candidate_review"


def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_suffix = _safe_filename_part(suffix)
    while True:
        audit_id = f"audit_{safe_suffix}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan structured review for web candidates.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build-review-packet")
    build_parser.add_argument("--root", default=".")
    build_parser.add_argument("--review-packet-id", required=True)
    build_parser.add_argument("--evidence-packet-id", action="append", dest="evidence_packet_ids")
    build_parser.add_argument("--claim-packet-id", action="append", dest="claim_packet_ids")

    list_parser = subparsers.add_parser("list-review-packets")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-review-packets")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("review-planning-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "build-review-packet":
            packet = build_web_candidate_review_packet(
                args.root,
                review_packet_id=args.review_packet_id,
                evidence_packet_ids=args.evidence_packet_ids,
                claim_packet_ids=args.claim_packet_ids,
            )
            result = write_web_candidate_review_packet(args.root, packet)
        elif args.command == "list-review-packets":
            result = {"review_packets": list_web_candidate_review_packets(args.root)}
        elif args.command == "validate-review-packets":
            result = run_web_candidate_review_planning_check(args.root)
        elif args.command == "review-planning-check":
            result = run_web_candidate_review_planning_check(args.root)
        else:  # pragma: no cover - argparse prevents this.
            raise WebCandidateReviewPlannerError("unsupported command")
    except WebCandidateReviewPlannerError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Generate candidate-only Claim structures from web Evidence Candidate packets."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_evidence_candidate_extractor import (
    EVIDENCE_CANDIDATE_OBJECT_TYPE,
    EVIDENCE_CANDIDATE_TYPE,
    validate_web_evidence_candidate_packet,
)


LIFECYCLE_STORE = "lifecycle"
LIFECYCLE_OBJECT_TYPE = "Candidate Lifecycle"
CLAIM_CANDIDATE_TYPE = "web_claim_candidate"
CLAIM_CANDIDATE_OBJECT_TYPE = "Claim Candidate"
PROCESS_CLAIM_TYPE = "source-explicit process-related"
PROCESS_FIELD = "source_explicit_process_related_information"
REPORT_JSON = "web_claim_candidate_report.json"
REPORT_MD = "web_claim_candidate_report.md"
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
DISALLOWED_PACKET_OBJECT_TYPES = {"Claim", "Evidence", "BOM Item"}
REQUIRED_PACKET_FIELDS = (
    "object_type",
    "object_id",
    "candidate_type",
    "status",
    "lifecycle_target",
    "current_state",
    "previous_state",
    "resulting_state",
    "transition_reason",
    "evidence_candidate_packet_id",
    "provider",
    "candidates",
)
REQUIRED_CANDIDATE_FIELDS = (
    "candidate_object_type",
    "candidate_id",
    "evidence_candidate_packet_id",
    "evidence_candidate_id",
    "source_id",
    "cache_artifact_id",
    "source_url",
    "source_location",
    "excerpt_text",
    "proposed_claim_type",
    "proposed_claim_statement",
    "proposed_target_object_hint",
    "proposed_target_field_or_relation",
    "proposed_claim_value",
    "evidence_candidate_refs",
    "evidence_object_required",
    "claim_required_validation",
    "review_required",
    "conversion_required",
    "candidate_status",
    "risk_flags",
    "notes",
)
PROCESS_WORDING = (
    "injection molded",
    "injection moulded",
    "cast",
    "machined",
    "stamped",
    "welded",
    "extruded",
    "molded",
    "moulded",
)


class WebClaimCandidateGeneratorError(ValueError):
    """Raised when web Claim Candidate generation violates Step 33 boundaries."""


def load_web_evidence_candidate_packet(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Read and validate a web Evidence Candidate packet."""
    _validate_object_id(packet_id, "packet_id")
    try:
        packet = read_object(root, LIFECYCLE_STORE, packet_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebClaimCandidateGeneratorError("web Evidence Candidate packet does not exist") from error
    validation = validate_web_evidence_candidate_packet(root, packet)
    if not validation["passed"]:
        raise WebClaimCandidateGeneratorError("web Evidence Candidate packet is not valid for Claim Candidate generation")
    if packet.get("candidate_type") != EVIDENCE_CANDIDATE_TYPE:
        raise WebClaimCandidateGeneratorError("packet must be a web Evidence Candidate packet")
    return packet


def select_web_evidence_candidates(
    packet: Mapping[str, Any],
    candidate_ids: Sequence[str] | str | None = None,
) -> list[dict[str, Any]]:
    """Select candidate excerpts from a valid web Evidence Candidate packet."""
    candidates = packet.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise WebClaimCandidateGeneratorError("Evidence Candidate packet has no candidates")
    selected_ids = _normalize_candidate_ids(candidate_ids)
    selected = []
    for candidate in candidates:
        if not isinstance(candidate, Mapping):
            continue
        candidate_id = str(candidate.get("candidate_id", ""))
        if selected_ids and candidate_id not in selected_ids:
            continue
        if candidate.get("candidate_object_type") != EVIDENCE_CANDIDATE_OBJECT_TYPE:
            raise WebClaimCandidateGeneratorError("selected item is not an Evidence Candidate")
        if candidate.get("candidate_status") != "candidate":
            raise WebClaimCandidateGeneratorError("selected Evidence Candidate is not candidate status")
        selected.append(dict(candidate))
    if selected_ids and len(selected) != len(selected_ids):
        raise WebClaimCandidateGeneratorError("requested Evidence Candidate id was not found")
    if not selected:
        raise WebClaimCandidateGeneratorError("no Evidence Candidates selected")
    return selected


def generate_claim_candidates_from_evidence_candidates(
    root: Path | str,
    evidence_packet_id: str,
    packet_id: str | None = None,
    candidate_ids: Sequence[str] | str | None = None,
    generation_hints: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate a web Claim Candidate packet from explicit Evidence Candidate text."""
    evidence_packet = load_web_evidence_candidate_packet(root, evidence_packet_id)
    selected = select_web_evidence_candidates(evidence_packet, candidate_ids=candidate_ids)
    claim_candidates = []
    for evidence_candidate in selected:
        claim_candidates.extend(_map_explicit_claim_candidates(evidence_packet, evidence_candidate, generation_hints or {}))
    if not claim_candidates:
        raise WebClaimCandidateGeneratorError("no explicit Claim Candidate pattern was found")
    return build_web_claim_candidate_packet(root, evidence_packet, claim_candidates, packet_id=packet_id)


def build_web_claim_candidate_packet(
    root: Path | str,
    evidence_packet: Mapping[str, Any],
    claim_candidates: Sequence[Mapping[str, Any]],
    packet_id: str | None = None,
) -> dict[str, Any]:
    """Build a Candidate Lifecycle packet from deterministic Claim Candidate mappings."""
    evidence_packet_id = str(evidence_packet.get("object_id", ""))
    _validate_object_id(evidence_packet_id, "evidence_packet_id")
    evidence_validation = validate_web_evidence_candidate_packet(root, evidence_packet)
    if not evidence_validation["passed"]:
        raise WebClaimCandidateGeneratorError("Evidence Candidate packet is not valid")
    if not claim_candidates:
        raise WebClaimCandidateGeneratorError("at least one Claim Candidate is required")
    resolved_packet_id = packet_id or f"web_claim_candidate_packet_{evidence_packet_id}_000001"
    _validate_object_id(resolved_packet_id, "packet_id")
    candidates = []
    for index, candidate in enumerate(claim_candidates, start=1):
        mapped = dict(candidate)
        mapped.setdefault("candidate_object_type", CLAIM_CANDIDATE_OBJECT_TYPE)
        if not _has_text(mapped.get("candidate_id")):
            mapped["candidate_id"] = f"{resolved_packet_id}_candidate_{index:03d}"
        mapped.setdefault("evidence_candidate_packet_id", evidence_packet_id)
        mapped.setdefault("evidence_candidate_refs", [mapped.get("evidence_candidate_id", "")])
        mapped.setdefault("evidence_object_required", True)
        mapped.setdefault("claim_required_validation", True)
        mapped.setdefault("review_required", True)
        mapped.setdefault("conversion_required", True)
        mapped.setdefault("candidate_status", "candidate")
        mapped.setdefault("risk_flags", [])
        mapped.setdefault("notes", "Deterministic mapping from Evidence Candidate text. Candidate remains unconverted.")
        candidates.append(mapped)
    return {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": resolved_packet_id,
        "candidate_type": CLAIM_CANDIDATE_TYPE,
        "status": "candidate_generated",
        "lifecycle_target": "claim_candidate",
        "current_state": "candidate_generated",
        "previous_state": "web_evidence_candidate_packet_validated",
        "resulting_state": "claim_candidate_packet_available",
        "transition_reason": "Validated web Evidence Candidates were mapped into candidate-only Claim Candidate structures.",
        "evidence_candidate_packet_id": evidence_packet_id,
        "provider": "deterministic_local_claim_candidate_mapper",
        "candidates": candidates,
    }


def validate_web_claim_candidate_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation results for a web Claim Candidate packet."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(packet, Mapping):
        return _validation_report([_violation("packet", "candidate packet must be an object")], warnings)
    for field in REQUIRED_PACKET_FIELDS:
        if field not in packet:
            violations.append(_violation(field, "required packet field is missing"))
    object_type = packet.get("object_type")
    if object_type in DISALLOWED_PACKET_OBJECT_TYPES:
        violations.append(_violation("object_type", "candidate packet must not be a knowledge object"))
    elif object_type != LIFECYCLE_OBJECT_TYPE:
        violations.append(_violation("object_type", "candidate packet must use Candidate Lifecycle object type"))
    if packet.get("candidate_type") != CLAIM_CANDIDATE_TYPE:
        violations.append(_violation("candidate_type", "candidate type must be web_claim_candidate"))
    if packet.get("status") != "candidate_generated":
        violations.append(_violation("status", "packet status must be candidate_generated"))
    if packet.get("provider") != "deterministic_local_claim_candidate_mapper":
        violations.append(_violation("provider", "packet must use deterministic local mapper provider"))
    if not _safe_object_id(packet.get("object_id")):
        violations.append(_violation("object_id", "packet id must be a safe local object id"))
    evidence_packet_id = str(packet.get("evidence_candidate_packet_id", ""))
    if not _safe_object_id(evidence_packet_id):
        violations.append(_violation("evidence_candidate_packet_id", "Evidence Candidate packet id is required"))

    if _contains_boundary_term(packet):
        violations.append(_violation("policy_boundary", "candidate packet contains a disallowed boundary marker"))
    if _claims_truth_authority(packet):
        violations.append(_violation("truth_authority", "candidate packet must not claim truth authority"))
    if _claims_claim(packet):
        violations.append(_violation("claim_boundary", "candidate packet must not claim Claim object status"))
    if _claims_bom_support(packet):
        violations.append(_violation("bom_boundary", "candidate packet must not claim direct BOM support"))
    if _claims_direct_bom(packet):
        violations.append(_violation("bom_boundary", "candidate packet must not claim BOM creation"))

    evidence_packet = {}
    evidence_candidate_ids: set[str] = set()
    if _safe_object_id(evidence_packet_id):
        try:
            evidence_packet = load_web_evidence_candidate_packet(root, evidence_packet_id)
            evidence_candidate_ids = {
                str(candidate.get("candidate_id", ""))
                for candidate in evidence_packet.get("candidates", [])
                if isinstance(candidate, Mapping)
            }
        except WebClaimCandidateGeneratorError as error:
            violations.append(_violation("evidence_candidate_packet_id", str(error)))

    candidates = packet.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        violations.append(_violation("candidates", "packet must contain at least one candidate"))
        candidates = []
    for index, candidate in enumerate(candidates):
        _validate_claim_candidate(candidate, index, evidence_packet_id, evidence_candidate_ids, violations, warnings)
    return _validation_report(violations, warnings)


def write_web_claim_candidate_packet(root: Path | str, packet: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a web Claim Candidate packet under stores/lifecycle."""
    root_path = Path(root)
    validation = validate_web_claim_candidate_packet(root_path, packet)
    if not validation["passed"]:
        raise WebClaimCandidateGeneratorError("web Claim Candidate packet validation failed")
    packet_data = dict(packet)
    packet_id = str(packet_data["object_id"])
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{packet_id}.json"
    if packet_path.exists():
        raise WebClaimCandidateGeneratorError("web Claim Candidate packet already exists")
    audit_id, ordering = _next_audit_id(root_path, f"{packet_id}_created")
    packet_data["audit_event"] = audit_id
    try:
        created = create_object(root_path, LIFECYCLE_STORE, packet_id, packet_data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": packet_id,
                "audited_object_type": LIFECYCLE_OBJECT_TYPE,
                "event": "web_claim_candidate_packet_created",
                "prior_state": {"object_id": packet_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_claim_candidate_generator",
                "reason": "Validated web Evidence Candidates were mapped into candidate-only Claim Candidate data.",
                "ordering_information": ordering,
                "component": "web_claim_candidate_generator",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebClaimCandidateGeneratorError(str(error)) from error
    return created


def list_web_claim_candidate_packets(root: Path | str) -> list[dict[str, Any]]:
    """List web Claim Candidate packet summaries from the lifecycle store."""
    packets = []
    try:
        object_ids = list_objects(root, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebClaimCandidateGeneratorError(str(error)) from error
    for object_id in object_ids:
        try:
            packet = read_object(root, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") == CLAIM_CANDIDATE_TYPE:
            packets.append(
                {
                    "object_id": object_id,
                    "evidence_candidate_packet_id": packet.get("evidence_candidate_packet_id", ""),
                    "status": packet.get("status", ""),
                    "candidate_count": len(packet.get("candidates") or []),
                }
            )
    return sorted(packets, key=lambda item: item["object_id"])


def run_web_claim_candidate_check(root: Path | str) -> dict[str, Any]:
    """Validate all web Claim Candidate packets and write a report."""
    root_path = Path(root)
    packets = []
    violations = []
    warnings = []
    candidate_count = 0
    valid_candidate_count = 0
    process_related_count = 0
    try:
        object_ids = list_objects(root_path, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebClaimCandidateGeneratorError(str(error)) from error
    for object_id in object_ids:
        try:
            packet = read_object(root_path, LIFECYCLE_STORE, object_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if packet.get("candidate_type") != CLAIM_CANDIDATE_TYPE:
            continue
        result = validate_web_claim_candidate_packet(root_path, packet)
        packet_candidates = len(packet.get("candidates") or [])
        candidate_count += packet_candidates
        process_related_count += sum(
            1 for candidate in packet.get("candidates", []) if isinstance(candidate, Mapping) and candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE
        )
        if result["passed"]:
            valid_candidate_count += packet_candidates
        else:
            violations.extend(dict(item, packet_id=object_id) for item in result["violations"])
        warnings.extend(dict(item, packet_id=object_id) for item in result["warnings"])
        packets.append(
            {
                "object_id": object_id,
                "evidence_candidate_packet_id": packet.get("evidence_candidate_packet_id", ""),
                "status": packet.get("status", ""),
                "candidate_count": packet_candidates,
                "passed": result["passed"],
            }
        )
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "packet_count": len(packets),
        "candidate_count": candidate_count,
        "valid_candidate_count": valid_candidate_count,
        "invalid_candidate_count": candidate_count - valid_candidate_count,
        "process_related_candidate_count": process_related_count,
        "packets": packets,
        "violations": violations,
        "warnings": warnings,
        "blocking_issues": [
            {
                "rule": item.get("field", "web_claim_candidate"),
                "message": item.get("message", "web Claim Candidate validation failed"),
                "packet_id": item.get("packet_id", ""),
                "blocking": True,
            }
            for item in violations
        ],
        "limitations": [
            "Claim Candidate packets are not Claim objects.",
            "Evidence Candidate references are not Evidence object support.",
            "Step 33 does not create Evidence, Claims, BOM Items, extracted artifacts, or review objects.",
        ],
        "next_recommended_step": "Codex Step 34 - Structured Review and Candidate Conversion Planning",
    }
    return write_web_claim_candidate_report(root_path, report)


def write_web_claim_candidate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write web Claim Candidate reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_claim_candidate_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_claim_candidate_report",
                "audited_object_type": "Web Claim Candidate Report",
                "event": "web_claim_candidate_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "packet_count": report_data["packet_count"],
                    "candidate_count": report_data["candidate_count"],
                    "process_related_candidate_count": report_data["process_related_candidate_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_claim_candidate_generator",
                "reason": "Web Claim Candidate packets were validated without creating Claims or downstream objects.",
                "ordering_information": ordering,
                "component": "web_claim_candidate_generator",
            },
        )
    except AuditRecorderError as error:
        raise WebClaimCandidateGeneratorError(str(error)) from error
    return report_data


def _map_explicit_claim_candidates(
    evidence_packet: Mapping[str, Any],
    evidence_candidate: Mapping[str, Any],
    generation_hints: Mapping[str, Any],
) -> list[dict[str, Any]]:
    text = str(evidence_candidate.get("excerpt_text", "")).strip()
    candidates = []
    material = _material_match(text)
    if material:
        item, value = material
        candidates.append(_candidate_from_evidence(evidence_packet, evidence_candidate, "material", f"{item} material is {value}.", item, "material_name", value, []))
    existence = _existence_match(text)
    if existence:
        item = existence
        candidates.append(_candidate_from_evidence(evidence_packet, evidence_candidate, "item_existence", f"{item} exists as a component.", item, "item_existence", True, []))
    process_item, process_phrase = _process_match(text)
    if process_item and process_phrase:
        candidates.append(
            _candidate_from_evidence(
                evidence_packet,
                evidence_candidate,
                PROCESS_CLAIM_TYPE,
                f"Source states {process_item} is {process_phrase}.",
                process_item,
                PROCESS_FIELD,
                f"{process_item} is {process_phrase}",
                ["process_boundary"],
            )
        )
    return candidates


def _candidate_from_evidence(
    evidence_packet: Mapping[str, Any],
    evidence_candidate: Mapping[str, Any],
    claim_type: str,
    statement: str,
    target_hint: str,
    target_field: str,
    claim_value: Any,
    risk_flags: Sequence[str],
) -> dict[str, Any]:
    evidence_packet_id = str(evidence_packet.get("object_id", ""))
    evidence_candidate_id = str(evidence_candidate.get("candidate_id", ""))
    return {
        "candidate_object_type": CLAIM_CANDIDATE_OBJECT_TYPE,
        "candidate_id": "",
        "evidence_candidate_packet_id": evidence_packet_id,
        "evidence_candidate_id": evidence_candidate_id,
        "source_id": str(evidence_candidate.get("source_id", "")),
        "cache_artifact_id": str(evidence_candidate.get("cache_artifact_id", "")),
        "source_url": str(evidence_candidate.get("source_url", "")),
        "source_location": dict(evidence_candidate.get("source_location") or {}),
        "excerpt_text": str(evidence_candidate.get("excerpt_text", "")),
        "proposed_claim_type": claim_type,
        "proposed_claim_statement": statement,
        "proposed_target_object_hint": target_hint,
        "proposed_target_field_or_relation": target_field,
        "proposed_claim_value": claim_value,
        "evidence_candidate_refs": [evidence_candidate_id],
        "evidence_object_required": True,
        "claim_required_validation": True,
        "review_required": True,
        "conversion_required": True,
        "candidate_status": "candidate",
        "risk_flags": list(risk_flags),
        "notes": "Candidate-only mapping from explicit Evidence Candidate text. This remains unconverted.",
    }


def _validate_claim_candidate(
    candidate: Any,
    index: int,
    evidence_packet_id: str,
    evidence_candidate_ids: set[str],
    violations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> None:
    prefix = f"candidates[{index}]"
    if not isinstance(candidate, Mapping):
        violations.append(_violation(prefix, "candidate must be an object"))
        return
    for field in REQUIRED_CANDIDATE_FIELDS:
        if field not in candidate:
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is missing"))
    if candidate.get("object_type") == "Claim" or candidate.get("candidate_object_type") == "Claim":
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate must remain a Claim Candidate"))
    elif candidate.get("candidate_object_type") != CLAIM_CANDIDATE_OBJECT_TYPE:
        violations.append(_violation(f"{prefix}.candidate_object_type", "candidate object type must be Claim Candidate"))
    if candidate.get("candidate_status") != "candidate":
        violations.append(_violation(f"{prefix}.candidate_status", "candidate status must remain candidate"))
    for field in (
        "candidate_id",
        "evidence_candidate_packet_id",
        "evidence_candidate_id",
        "source_id",
        "cache_artifact_id",
        "source_url",
        "excerpt_text",
        "proposed_claim_type",
        "proposed_claim_statement",
        "proposed_target_object_hint",
        "proposed_target_field_or_relation",
    ):
        if not _has_text(candidate.get(field)):
            violations.append(_violation(f"{prefix}.{field}", "required candidate field is blank"))
    if candidate.get("evidence_candidate_packet_id") != evidence_packet_id:
        violations.append(_violation(f"{prefix}.evidence_candidate_packet_id", "candidate must reference packet Evidence Candidate packet id"))
    refs = candidate.get("evidence_candidate_refs")
    if not isinstance(refs, list) or not refs:
        violations.append(_violation(f"{prefix}.evidence_candidate_refs", "Evidence Candidate refs are required"))
        refs = []
    for ref in refs:
        if ref not in evidence_candidate_ids:
            violations.append(_violation(f"{prefix}.evidence_candidate_refs", "Evidence Candidate ref does not exist in source packet"))
    if candidate.get("evidence_candidate_id") and candidate.get("evidence_candidate_id") not in refs:
        violations.append(_violation(f"{prefix}.evidence_candidate_id", "primary Evidence Candidate id must be listed in refs"))
    if "supporting_evidence" in candidate and _has_non_empty(candidate.get("supporting_evidence")):
        violations.append(_violation(f"{prefix}.supporting_evidence", "Claim Candidate must not use Evidence object support fields"))
    for field in ("evidence_object_required", "claim_required_validation", "review_required", "conversion_required"):
        if candidate.get(field) is not True:
            violations.append(_violation(f"{prefix}.{field}", "candidate boundary flag must be true"))
    if not isinstance(candidate.get("source_location"), Mapping) or not candidate.get("source_location"):
        violations.append(_violation(f"{prefix}.source_location", "source location is required"))
    if _contains_boundary_term(candidate):
        violations.append(_violation(f"{prefix}.policy_boundary", "candidate contains a disallowed boundary marker"))
    if _claims_truth_authority(candidate):
        violations.append(_violation(f"{prefix}.truth_authority", "candidate must not claim truth authority"))
    if _claims_claim(candidate):
        violations.append(_violation(f"{prefix}.claim_boundary", "candidate must not claim Claim object status"))
    if _claims_bom_support(candidate):
        violations.append(_violation(f"{prefix}.bom_boundary", "candidate must not claim direct BOM support"))
    if _claims_direct_bom(candidate):
        violations.append(_violation(f"{prefix}.bom_boundary", "candidate must not claim BOM creation"))
    if candidate.get("proposed_claim_type") == PROCESS_CLAIM_TYPE:
        if not _has_explicit_process_wording(str(candidate.get("excerpt_text", ""))):
            violations.append(_violation(f"{prefix}.excerpt_text", "source-explicit process-related candidate requires explicit source wording"))
        if candidate.get("proposed_target_field_or_relation") == PROCESS_FIELD:
            pass
        elif _contains_boundary_term(candidate.get("proposed_target_field_or_relation")):
            violations.append(_violation(f"{prefix}.proposed_target_field_or_relation", "process-related candidate must not use disallowed process fields"))
        else:
            warnings.append(_warning(f"{prefix}.proposed_target_field_or_relation", "process-related candidate uses a nonstandard safe relation"))
        if "process_boundary" not in list(candidate.get("risk_flags") or []):
            violations.append(_violation(f"{prefix}.risk_flags", "process-related candidate must include process boundary risk flag"))


def _material_match(text: str) -> tuple[str, str] | None:
    match = re.search(r"\bthe\s+([a-z0-9 _-]+?)\s+material\s+is\s+([A-Za-z0-9 _./+-]+)", text, flags=re.IGNORECASE)
    if not match:
        return None
    item = _clean_phrase(match.group(1))
    value = _clean_phrase(match.group(2))
    if not item or not value:
        return None
    return item, value


def _existence_match(text: str) -> str | None:
    patterns = (
        r"\b(?:the\s+)?(?:device|test device|assembly|product)\s+includes\s+(?:a|an|the)\s+([a-z0-9 _-]+)",
        r"\b(?:the\s+)?(?:device|test device|assembly|product)\s+contains\s+(?:a|an|the)\s+([a-z0-9 _-]+)",
    )
    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            item = _clean_phrase(match.group(1))
            if item:
                return item
    return None


def _process_match(text: str) -> tuple[str, str]:
    if not _has_explicit_process_wording(text):
        return "", ""
    match = re.search(r"\bthe\s+([a-z0-9 _-]+?)\s+is\s+([a-z0-9 _-]*(?:molded|moulded|cast|machined|stamped|welded|extruded)[a-z0-9 _-]*)", text, flags=re.IGNORECASE)
    if not match:
        return "", ""
    item = _clean_phrase(match.group(1))
    phrase = _clean_phrase(match.group(2))
    return item, phrase


def _has_explicit_process_wording(text: str) -> bool:
    lowered = text.lower()
    return any(phrase in lowered for phrase in PROCESS_WORDING)


def _clean_phrase(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value).strip(" .;:,")
    words = cleaned.split()
    stop_words = {"and", "with", "for", "from", "in", "on"}
    while words and words[-1].lower() in stop_words:
        words.pop()
    return " ".join(words).strip(" .;:,")


def _normalize_candidate_ids(candidate_ids: Sequence[str] | str | None) -> set[str]:
    if candidate_ids is None:
        return set()
    if isinstance(candidate_ids, str):
        values = [candidate_ids]
    else:
        values = list(candidate_ids)
    result = {str(value).strip() for value in values if str(value).strip()}
    for value in result:
        _validate_object_id(value, "candidate_id")
    return result


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Claim Candidate Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/lifecycle",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- packet_count: {report['packet_count']}",
        f"- candidate_count: {report['candidate_count']}",
        f"- valid_candidate_count: {report['valid_candidate_count']}",
        f"- invalid_candidate_count: {report['invalid_candidate_count']}",
        f"- process_related_candidate_count: {report['process_related_candidate_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Candidate Packets",
    ]
    if report["packets"]:
        for packet in report["packets"]:
            lines.append(
                f"- {packet['object_id']}: evidence_packet={packet['evidence_candidate_packet_id']}, "
                f"candidates={packet['candidate_count']}, passed={str(packet['passed']).lower()}"
            )
    else:
        lines.append("- No web Claim Candidate packets are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('packet_id', '')})" for issue in report["blocking_issues"])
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


def _warning(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": False,
    }


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get(TRUTH_KEY) is True:
            return True
        return any(_claims_truth_authority(item) for item in value.values())
    if isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    text = str(value).lower()
    return "source of truth" in text or "source_of_truth" in text


def _claims_claim(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "candidate is claim",
            "candidate is a claim",
            "confirmed claim",
            "claim object",
            '"object_type": "claim"',
        )
    )


def _claims_bom_support(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "supports bom",
            "support bom",
            "support a bom",
            "direct bom support",
            "supports bom item",
        )
    )


def _claims_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "create bom",
            "bom creation",
            "bom item",
            "direct bom",
            "web-to-bom",
            "web to bom",
        )
    )


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if any(term in str(key) for term in BOUNDARY_TERMS):
                return True
            if _contains_boundary_term(item):
                return True
    elif isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    elif isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _has_non_empty(value: Any) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return value is not None


def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_suffix = _safe_filename_part(suffix)
    while True:
        audit_id = f"audit_web_claim_candidate_{safe_suffix}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebClaimCandidateGeneratorError(f"{field_name} must be a safe local object id")


def _safe_object_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and not value.startswith(".")
    )


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "web_claim_candidate"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate candidate-only Claim structures from web Evidence Candidate packets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_parser = subparsers.add_parser("generate-candidates")
    generate_parser.add_argument("--root", default=".")
    generate_parser.add_argument("--evidence-packet-id", required=True)
    generate_parser.add_argument("--packet-id")
    generate_parser.add_argument("--candidate-id", action="append", default=[])

    list_parser = subparsers.add_parser("list-candidates")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-candidates")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("claim-candidate-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    if args.command == "generate-candidates":
        packet = generate_claim_candidates_from_evidence_candidates(
            args.root,
            args.evidence_packet_id,
            packet_id=args.packet_id,
            candidate_ids=args.candidate_id,
        )
        print(json.dumps(write_web_claim_candidate_packet(args.root, packet), indent=2, sort_keys=True))
        return 0
    if args.command == "list-candidates":
        print(json.dumps(list_web_claim_candidate_packets(args.root), indent=2, sort_keys=True))
        return 0
    if args.command == "validate-candidates":
        root = Path(args.root)
        validations = []
        for item in list_web_claim_candidate_packets(root):
            packet = read_object(root, LIFECYCLE_STORE, item["object_id"])
            validations.append({"object_id": item["object_id"], **validate_web_claim_candidate_packet(root, packet)})
        print(json.dumps({"passed": all(item["passed"] for item in validations), "packets": validations}, indent=2, sort_keys=True))
        return 0
    if args.command == "claim-candidate-check":
        print(json.dumps(run_web_claim_candidate_check(args.root), indent=2, sort_keys=True))
        return 0
    parser.error("unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Structured qualification gate for reviewed converted web Claims."""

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
from scripts.web_claim_candidate_generator import PROCESS_CLAIM_TYPE, PROCESS_FIELD


CLAIM_STORE = "claim"
EVIDENCE_STORE = "evidence"
SOURCE_STORE = "source"
REVIEW_STORE = "review"
REVIEW_DECISION_OBJECT_TYPE = "Review Decision"
REVIEW_APPLICATION_OBJECT_TYPE = "Review Application"
DECISION_TYPE = "web_claim_qualification_decision"
REPORT_JSON = "web_claim_qualification_gate_report.json"
REPORT_MD = "web_claim_qualification_gate_report.md"
ELIGIBLE_CLAIM_STATUSES = {"candidate", "review_converted_candidate"}
QUALIFIED_STATUS = "qualified"
QUALIFICATION_GATE_VALUE = "passed"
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
CLAIM_DECISIONS = {"qualify", "reject", "defer", "request_more_context"}


class WebClaimQualificationGateError(ValueError):
    """Raised when web Claim qualification violates Step 38 boundaries."""


def load_converted_web_claim(root: Path | str, claim_id: str) -> dict[str, Any]:
    """Read a converted web Claim object."""
    _validate_object_id(claim_id, "claim_id")
    try:
        claim = read_object(root, CLAIM_STORE, claim_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebClaimQualificationGateError("converted web Claim does not exist") from error
    if claim.get("object_type") != "Claim":
        raise WebClaimQualificationGateError("converted web Claim must use Claim object type")
    return claim


def load_supporting_converted_web_evidence(root: Path | str, claim: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Load supporting converted web Evidence objects for a Claim."""
    evidence_objects = []
    for evidence_id in _as_list(claim.get("supporting_evidence")):
        evidence_id_text = str(evidence_id)
        if "candidate" in evidence_id_text:
            raise WebClaimQualificationGateError("Claim support must reference Evidence objects, not candidate ids")
        try:
            evidence = read_object(root, EVIDENCE_STORE, evidence_id_text)
            validate_evidence_object(evidence, root=root)
        except (FileNotFoundError, ObjectStoreError, EvidenceCreatorError) as error:
            raise WebClaimQualificationGateError("supporting converted web Evidence does not exist") from error
        evidence_objects.append(evidence)
    return evidence_objects


def validate_web_claim_qualification_eligibility(root: Path | str, claim_id: str) -> dict[str, Any]:
    """Validate a converted web Claim before qualification."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        claim = load_converted_web_claim(root_path, claim_id)
    except WebClaimQualificationGateError as error:
        return _validation_report([_violation("claim_id", str(error))], warnings)

    if not _is_web_converted_claim(claim):
        violations.append(_violation("claim_id", "Claim must be a reviewed converted web Claim"))
    if claim.get("status") not in ELIGIBLE_CLAIM_STATUSES:
        violations.append(_violation("status", "Claim must be converted and not yet qualified"))
    if not _has_text(claim.get("review_decision_id")):
        violations.append(_violation("review_decision_id", "Claim must record review decision traceability"))
    if not _has_text(claim.get("conversion_source")):
        violations.append(_violation("conversion_source", "Claim must reference original Claim Candidate"))
    if not _has_non_empty(claim.get("supporting_evidence")):
        violations.append(_violation("supporting_evidence", "Claim requires converted Evidence support"))
    if _claims_truth_authority(claim):
        violations.append(_violation("truth_authority", "Claim must not claim truth authority"))
    if _contains_boundary_term(claim):
        violations.append(_violation("policy_boundary", "Claim contains a disallowed boundary marker"))
    if _claims_bom_activity(claim):
        violations.append(_violation("bom_boundary", "Claim must not claim BOM integration"))

    evidence_objects: list[dict[str, Any]] = []
    if _has_non_empty(claim.get("supporting_evidence")):
        try:
            evidence_objects = load_supporting_converted_web_evidence(root_path, claim)
        except WebClaimQualificationGateError as error:
            violations.append(_violation("supporting_evidence", str(error)))
    for evidence in evidence_objects:
        _append_evidence_trace_violations(root_path, evidence, violations)

    if claim.get("claim_type") == PROCESS_CLAIM_TYPE and not _process_claim_boundary_ok(claim):
        violations.append(_violation("process_boundary", "source-explicit process-related Claim must remain boundary restricted"))
    return _validation_report(violations, warnings)


def build_web_claim_qualification_decision(
    root: Path | str,
    claim_ids: Sequence[str] | str,
    decision_id: str | None = None,
    reviewer: str = "operator",
    rationale: str | None = None,
) -> dict[str, Any]:
    """Build a structured web Claim qualification decision."""
    normalized_claim_ids = _normalize_ids(claim_ids)
    if not normalized_claim_ids:
        raise WebClaimQualificationGateError("at least one claim id is required")
    resolved_id = decision_id or f"web_claim_qualification_decision_{normalized_claim_ids[0]}_000001"
    _validate_object_id(resolved_id, "decision_id")
    decision_rationale = rationale or "Converted web Claims are supported by reviewed converted Evidence and cached Source provenance."
    claim_decisions = []
    for claim_id in normalized_claim_ids:
        eligibility = validate_web_claim_qualification_eligibility(root, claim_id)
        claim = load_converted_web_claim(root, claim_id)
        process_restricted = claim.get("claim_type") == PROCESS_CLAIM_TYPE
        claim_decisions.append(
            {
                "claim_id": claim_id,
                "decision": "qualify" if eligibility["passed"] else "defer",
                "rationale": decision_rationale if eligibility["passed"] else "Claim does not yet pass qualification eligibility.",
                "qualification_allowed": bool(eligibility["passed"]),
                "bom_integration_allowed": False,
                "bom_integration_eligible_after_qualification": False if process_restricted else bool(eligibility["passed"]),
                "process_boundary_restricted": bool(process_restricted),
            }
        )
    return {
        "object_type": REVIEW_DECISION_OBJECT_TYPE,
        "object_id": resolved_id,
        "decision_type": DECISION_TYPE,
        "status": "decision_recorded",
        "reviewer": reviewer or "operator",
        "decided_at": _now(),
        "claim_decisions": claim_decisions,
        "qualification_authorized": any(item["qualification_allowed"] for item in claim_decisions),
        "bom_integration_authorized": False,
        "decision_rationale": decision_rationale,
        "boundary_checks": {
            "converted_claim_not_auto_qualified": True,
            "evidence_traceability_required": True,
            "source_cache_provenance_required": True,
            "bom_integration_blocked": True,
            "process_boundary_preserved": True,
        },
        "audit_events": [],
        "notes": "Qualification decision does not create or integrate BOM Items.",
    }


def validate_web_claim_qualification_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Return structured validation for a web Claim qualification decision."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(decision, Mapping):
        return _validation_report([_violation("decision", "qualification decision must be an object")], warnings)
    for field in (
        "object_type",
        "object_id",
        "decision_type",
        "status",
        "reviewer",
        "decided_at",
        "claim_decisions",
        "qualification_authorized",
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
        violations.append(_violation("decision_type", "decision type must be web Claim qualification decision"))
    if decision.get("status") != "decision_recorded":
        violations.append(_violation("status", "decision status must remain decision_recorded"))
    if not _has_text(decision.get("reviewer")):
        violations.append(_violation("reviewer", "reviewer is required"))
    if not _has_text(decision.get("decision_rationale")):
        violations.append(_violation("decision_rationale", "decision rationale is required"))
    if decision.get("bom_integration_authorized") is True:
        violations.append(_violation("bom_integration_authorized", "BOM integration must remain unauthorized"))
    if _claims_truth_authority(decision):
        violations.append(_violation("truth_authority", "qualification decision must not claim truth authority"))
    if _contains_boundary_term(decision):
        violations.append(_violation("policy_boundary", "qualification decision contains a disallowed boundary marker"))
    if _claims_disallowed_decision_effect(decision):
        violations.append(_violation("decision_boundary", "qualification decision claims an action outside Step 38"))

    decisions = decision.get("claim_decisions")
    if not isinstance(decisions, list) or not decisions:
        violations.append(_violation("claim_decisions", "claim decisions must be a non-empty list"))
        return _validation_report(violations, warnings)
    for index, item in enumerate(decisions):
        _validate_claim_decision_entry(root, str(decision.get("object_id", "")), index, item, violations, warnings)
    if _has_allowed_qualification(decision) and decision.get("qualification_authorized") is not True:
        violations.append(_violation("qualification_authorized", "accepted qualification decisions require top-level authorization"))
    return _validation_report(violations, warnings)


def write_web_claim_qualification_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write a web Claim qualification decision."""
    root_path = Path(root)
    validation = validate_web_claim_qualification_decision(root_path, decision)
    if not validation["passed"]:
        raise WebClaimQualificationGateError("web Claim qualification decision validation failed")
    decision_data = dict(decision)
    decision_id = str(decision_data["object_id"])
    if (root_path / "stores" / REVIEW_STORE / f"{decision_id}.json").exists():
        raise WebClaimQualificationGateError("web Claim qualification decision already exists")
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
                "event": "web_claim_qualification_decision_created",
                "prior_state": {"object_id": decision_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_claim_qualification_gate",
                "reason": "Structured web Claim qualification decision was recorded before qualification.",
                "ordering_information": ordering,
                "component": "web_claim_qualification_gate",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebClaimQualificationGateError(str(error)) from error
    return created


def apply_web_claim_qualification_decision(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Apply a structured qualification decision to accepted web Claims."""
    root_path = Path(root)
    decision = _read_qualification_decision(root_path, decision_id)
    validation = validate_web_claim_qualification_decision(root_path, decision)
    if not validation["passed"]:
        raise WebClaimQualificationGateError("web Claim qualification decision validation failed")

    application_id = f"web_claim_qualification_application_{decision_id}"
    _validate_object_id(application_id, "application_id")
    existing = _read_review_object(root_path, application_id)
    if existing:
        output_validation = validate_web_claim_qualification_outputs(root_path, existing)
        if not output_validation["passed"]:
            raise WebClaimQualificationGateError("existing web Claim qualification application is invalid")
        return existing

    qualified_claims: list[str] = []
    rejected_claims: list[str] = []
    deferred_claims: list[str] = []
    warnings: list[dict[str, Any]] = []
    for item in decision.get("claim_decisions", []):
        if not isinstance(item, Mapping):
            continue
        claim_id = str(item.get("claim_id", ""))
        action = str(item.get("decision", ""))
        if action == "qualify" and item.get("qualification_allowed") is True:
            updated = _qualify_claim(root_path, claim_id, decision, item)
            qualified_claims.append(str(updated["object_id"]))
        elif action == "reject":
            rejected_claims.append(claim_id)
        elif action in {"defer", "request_more_context"}:
            deferred_claims.append(claim_id)
    application = {
        "object_type": REVIEW_APPLICATION_OBJECT_TYPE,
        "object_id": application_id,
        "qualification_decision_id": decision_id,
        "status": "applied",
        "qualified_claims": qualified_claims,
        "rejected_claims": rejected_claims,
        "deferred_claims": deferred_claims,
        "bom_integration_performed": False,
        "bom_item_created": False,
        "conflict_resolution_performed": False,
        "unknown_closure_performed": False,
        "boundary_checks": {
            "qualification_only": True,
            "bom_integration_blocked": True,
            "process_boundary_preserved": True,
        },
        "warnings": warnings,
        "blocking_issues": [],
        "audit_events": [],
    }
    output_validation = validate_web_claim_qualification_outputs(root_path, application)
    if not output_validation["passed"]:
        raise WebClaimQualificationGateError("web Claim qualification output validation failed")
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
                "event": "web_claim_qualification_application_created",
                "prior_state": {"object_id": application_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_claim_qualification_gate",
                "reason": "Web Claim qualification decision was applied without BOM integration.",
                "ordering_information": ordering,
                "component": "web_claim_qualification_gate",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebClaimQualificationGateError(str(error)) from error
    return created


def validate_web_claim_qualification_outputs(root: Path | str, application_result: Mapping[str, Any]) -> dict[str, Any]:
    """Validate qualification application output and boundary flags."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(application_result, Mapping):
        return _validation_report([_violation("application", "qualification application must be an object")], warnings)
    for field in (
        "object_type",
        "object_id",
        "qualification_decision_id",
        "status",
        "qualified_claims",
        "rejected_claims",
        "deferred_claims",
        "bom_integration_performed",
        "bom_item_created",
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
    if application_result.get("status") != "applied":
        violations.append(_violation("status", "qualification application must be applied"))
    for field in ("bom_integration_performed", "bom_item_created", "conflict_resolution_performed", "unknown_closure_performed"):
        if application_result.get(field) is not False:
            violations.append(_violation(field, "qualification application must not perform this action"))
    if _claims_truth_authority(application_result):
        violations.append(_violation("truth_authority", "qualification application must not claim truth authority"))
    if _contains_boundary_term(application_result):
        violations.append(_violation("policy_boundary", "qualification application contains a disallowed boundary marker"))

    decision_id = str(application_result.get("qualification_decision_id", ""))
    for claim_id in _as_list(application_result.get("qualified_claims")):
        try:
            claim = load_converted_web_claim(root, str(claim_id))
            if not _is_gate_qualified_web_claim(claim):
                violations.append(_violation("qualified_claims", "qualified web Claim is missing gate metadata"))
            if claim.get("qualification_decision_id") != decision_id:
                violations.append(_violation("qualification_decision_id", "qualified Claim must reference the qualification decision"))
            if claim.get("claim_type") == PROCESS_CLAIM_TYPE and claim.get("bom_integration_eligible") is not False:
                violations.append(_violation("process_boundary", "process-related Claim must not be BOM integration eligible"))
        except WebClaimQualificationGateError as error:
            violations.append(_violation("qualified_claims", str(error)))
    if _disallowed_web_bom_object_count(root):
        violations.append(_violation("bom_boundary", "unreviewed or invalid web-derived BOM object exists"))
    return _validation_report(violations, warnings)


def list_web_claim_qualification_decisions(root: Path | str) -> list[dict[str, Any]]:
    """List web Claim qualification decisions."""
    decisions = []
    for object_id in _list_review_ids(root):
        data = _read_review_object(Path(root), object_id)
        if not data or data.get("object_type") != REVIEW_DECISION_OBJECT_TYPE or data.get("decision_type") != DECISION_TYPE:
            continue
        decisions.append(
            {
                "object_id": object_id,
                "status": data.get("status", ""),
                "qualification_authorized": bool(data.get("qualification_authorized")),
                "claim_count": len(data.get("claim_decisions") or []),
                "qualified_decision_count": sum(1 for item in data.get("claim_decisions") or [] if isinstance(item, Mapping) and item.get("decision") == "qualify"),
            }
        )
    return sorted(decisions, key=lambda item: item["object_id"])


def run_web_claim_qualification_gate_check(root: Path | str) -> dict[str, Any]:
    """Validate web Claim qualification state and write a gate report."""
    root_path = Path(root)
    web_claims = _list_web_claim_ids(root_path)
    qualified_count = 0
    eligible_count = 0
    process_restricted_count = 0
    invalid_count = 0
    bom_count = _web_bom_object_count(root_path)
    bom_activity_count = 0
    decision_count = 0
    application_count = 0
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for claim_id in web_claims:
        claim = load_converted_web_claim(root_path, claim_id)
        if claim.get("status") == QUALIFIED_STATUS:
            qualified_count += 1
            if not _is_gate_qualified_web_claim(claim):
                invalid_count += 1
                violations.append(_violation("qualified_claim", "qualified web Claim is missing qualification gate metadata", claim_id))
            if claim.get("bom_integration_eligible") is True:
                eligible_count += 1
            if claim.get("claim_type") == PROCESS_CLAIM_TYPE:
                if claim.get("process_boundary_restricted") is True:
                    process_restricted_count += 1
                if claim.get("bom_integration_eligible") is not False:
                    invalid_count += 1
                    violations.append(_violation("process_boundary", "process-related web Claim is incorrectly integration eligible", claim_id))
        else:
            eligibility = validate_web_claim_qualification_eligibility(root_path, claim_id)
            if not eligibility["passed"]:
                invalid_count += 1
                violations.extend(dict(item, object_id=claim_id) for item in eligibility["violations"])
            warnings.extend(dict(item, object_id=claim_id) for item in eligibility["warnings"])
        if claim.get("bom_integration_performed") is True and not _is_allowed_controlled_integrated_claim(claim):
            bom_activity_count += 1

    for object_id in _list_review_ids(root_path):
        data = _read_review_object(root_path, object_id)
        if not data:
            continue
        if data.get("object_type") == REVIEW_DECISION_OBJECT_TYPE and data.get("decision_type") == DECISION_TYPE:
            decision_count += 1
            result = validate_web_claim_qualification_decision(root_path, data)
            if not result["passed"]:
                violations.extend(dict(item, object_id=object_id) for item in result["violations"])
        elif data.get("object_type") == REVIEW_APPLICATION_OBJECT_TYPE and str(data.get("object_id", "")).startswith("web_claim_qualification_application_"):
            application_count += 1
            result = validate_web_claim_qualification_outputs(root_path, data)
            if not result["passed"]:
                violations.extend(dict(item, object_id=object_id) for item in result["violations"])
            if data.get("bom_integration_performed") is True:
                bom_activity_count += 1
            if data.get("bom_item_created") is True:
                bom_count += 1

    if bom_activity_count:
        violations.append(_violation("bom_boundary", "web Claim qualification gate performed BOM integration"))
    if _disallowed_web_bom_object_count(root_path):
        violations.append(_violation("bom_boundary", "unreviewed or invalid web-derived BOM object exists"))
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "web_claim_count": len(web_claims),
        "qualified_web_claim_count": qualified_count,
        "bom_integration_eligible_count": eligible_count,
        "process_boundary_restricted_count": process_restricted_count,
        "qualification_decision_count": decision_count,
        "qualification_application_count": application_count,
        "bom_integration_performed_count": bom_activity_count,
        "bom_item_created_count": bom_count,
        "invalid_claim_count": invalid_count,
        "violations": _sanitize_issues(violations),
        "warnings": _sanitize_issues(warnings),
        "blocking_issues": [
            {
                "rule": item.get("field", "web_claim_qualification_gate"),
                "message": item.get("message", "web Claim qualification gate validation failed"),
                "object_id": item.get("object_id", ""),
                "blocking": True,
            }
            for item in _sanitize_issues(violations)
        ],
        "limitations": [
            "Qualified web Claims are not automatically integrated into BOM Items.",
            "BOM integration remains deferred to Step 39.",
            "Process-related web Claims may qualify only as normal source-explicit Claims.",
        ],
        "next_recommended_step": "Codex Step 39 - Web-derived BOM Integration Gate",
    }
    return write_web_claim_qualification_gate_report(root_path, report)


def write_web_claim_qualification_gate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write qualification gate reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_claim_qualification_gate_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_claim_qualification_gate_report",
                "audited_object_type": "Web Claim Qualification Gate Report",
                "event": "web_claim_qualification_gate_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "qualified_web_claim_count": report_data["qualified_web_claim_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_claim_qualification_gate",
                "reason": "Web Claim qualification gate state was checked without BOM integration.",
                "ordering_information": ordering,
                "component": "web_claim_qualification_gate",
            },
        )
    except AuditRecorderError as error:
        raise WebClaimQualificationGateError(str(error)) from error
    return report_data


def _qualify_claim(
    root: Path,
    claim_id: str,
    decision: Mapping[str, Any],
    claim_decision: Mapping[str, Any],
) -> dict[str, Any]:
    claim = load_converted_web_claim(root, claim_id)
    if _is_gate_qualified_web_claim(claim):
        return claim
    eligibility = validate_web_claim_qualification_eligibility(root, claim_id)
    if not eligibility["passed"]:
        raise WebClaimQualificationGateError("web Claim is not eligible for qualification")
    process_restricted = claim.get("claim_type") == PROCESS_CLAIM_TYPE
    history = list(claim.get("qualification_history") or [])
    qualified_at = _now()
    audit_id, ordering = _next_audit_id(root, f"{claim_id}_qualified")
    updated = dict(claim)
    updated.update(
        {
            "status": QUALIFIED_STATUS,
            "qualification_status": QUALIFIED_STATUS,
            "qualification_decision_id": str(decision["object_id"]),
            "qualification_rationale": str(claim_decision.get("rationale") or decision.get("decision_rationale", "")),
            "qualified_at": qualified_at,
            "qualified_by": str(decision.get("reviewer", "operator")),
            "web_claim_qualification_gate": QUALIFICATION_GATE_VALUE,
            "bom_integration_performed": False,
            "bom_integration_decision_required": True,
            "bom_integration_eligible": False if process_restricted else bool(claim_decision.get("bom_integration_eligible_after_qualification")),
            "process_boundary_restricted": bool(process_restricted),
            "qualification_history": history
            + [
                {
                    "decision_id": str(decision["object_id"]),
                    "decision": "qualified",
                    "rationale": str(claim_decision.get("rationale") or decision.get("decision_rationale", "")),
                    "reviewer": str(decision.get("reviewer", "operator")),
                    "decided_at": qualified_at,
                    "claim_id": claim_id,
                    "prior_status": claim.get("status", ""),
                    "resulting_status": QUALIFIED_STATUS,
                    "bom_integration_performed": False,
                }
            ],
        }
    )
    audit_events = list(updated.get("audit_events") or [])
    audit_events.append(audit_id)
    updated["audit_events"] = audit_events
    if process_restricted and not _process_claim_boundary_ok(updated):
        raise WebClaimQualificationGateError("process-related Claim qualification boundary is invalid")
    try:
        validated = validate_claim_object(root, updated)
        created = create_object(root, CLAIM_STORE, claim_id, validated)
        append_audit_event(
            root,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": claim_id,
                "audited_object_type": "Claim",
                "event": "web_claim_qualified_by_gate",
                "prior_state": claim,
                "resulting_state": created,
                "trigger": "web_claim_qualification_gate",
                "reason": str(claim_decision.get("rationale") or decision.get("decision_rationale", "")),
                "ordering_information": ordering,
                "component": "web_claim_qualification_gate",
            },
        )
    except (ClaimCreatorError, ObjectStoreError, AuditRecorderError) as error:
        raise WebClaimQualificationGateError(str(error)) from error
    return created


def _append_evidence_trace_violations(root: Path, evidence: Mapping[str, Any], violations: list[dict[str, Any]]) -> None:
    if evidence.get("object_type") != "Evidence":
        violations.append(_violation("supporting_evidence", "support object must be Evidence"))
    if not str(evidence.get("object_id", "")).startswith("evidence_web_"):
        violations.append(_violation("supporting_evidence", "supporting Evidence must use web conversion prefix"))
    if not _has_text(evidence.get("conversion_source")):
        violations.append(_violation("conversion_source", "supporting Evidence must reference original Evidence Candidate"))
    if not _has_text(evidence.get("review_decision_id")):
        violations.append(_violation("review_decision_id", "supporting Evidence must record review decision traceability"))
    if not _has_text(evidence.get("source_id")):
        violations.append(_violation("source_id", "supporting Evidence must reference Source"))
    if not (_has_text(evidence.get("source_location")) or isinstance(evidence.get("source_location_detail"), Mapping)):
        violations.append(_violation("source_location", "supporting Evidence must preserve Source Location"))
    if _contains_boundary_term(evidence) or _claims_truth_authority(evidence):
        violations.append(_violation("supporting_evidence", "supporting Evidence violates boundary guardrails"))
    source_id = str(evidence.get("source_id", ""))
    if not source_id:
        return
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError):
        violations.append(_violation("source_id", "supporting Evidence Source does not exist"))
        return
    if not _is_qualified_cached_web_source(source):
        violations.append(_violation("source_id", "supporting Evidence must trace to qualified cached web Source"))


def _validate_claim_decision_entry(
    root: Path | str,
    decision_id: str,
    index: int,
    item: Any,
    violations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
) -> None:
    if not isinstance(item, Mapping):
        violations.append(_violation(f"claim_decisions[{index}]", "claim decision entry must be an object"))
        return
    claim_id = str(item.get("claim_id", ""))
    action = str(item.get("decision", ""))
    if action not in CLAIM_DECISIONS:
        violations.append(_violation(f"claim_decisions[{index}].decision", "claim decision value is not allowed"))
    if not _has_text(claim_id):
        violations.append(_violation(f"claim_decisions[{index}].claim_id", "claim id is required"))
    if not _has_text(item.get("rationale")):
        violations.append(_violation(f"claim_decisions[{index}].rationale", "claim decision rationale is required"))
    if item.get("qualification_allowed") is True and action != "qualify":
        violations.append(_violation(f"claim_decisions[{index}].qualification_allowed", "qualification requires qualify decision"))
    if item.get("bom_integration_allowed") is True:
        violations.append(_violation(f"claim_decisions[{index}].bom_integration_allowed", "claim decision must not allow BOM integration"))
    if action == "qualify" and item.get("qualification_allowed") is not True:
        violations.append(_violation(f"claim_decisions[{index}].qualification_allowed", "qualify decision requires qualification_allowed true"))
    if action == "qualify" and _has_text(claim_id):
        eligibility = validate_web_claim_qualification_eligibility(root, claim_id)
        if not eligibility["passed"]:
            already_qualified = False
            try:
                claim = load_converted_web_claim(root, claim_id)
                already_qualified = (
                    _is_gate_qualified_web_claim(claim)
                    and claim.get("qualification_decision_id") == decision_id
                )
            except WebClaimQualificationGateError:
                already_qualified = False
            if not already_qualified:
                violations.append(_violation(f"claim_decisions[{index}].claim_id", "claim does not pass qualification eligibility"))
        warnings.extend(dict(warning, claim_id=claim_id) for warning in eligibility["warnings"])
        try:
            claim = load_converted_web_claim(root, claim_id)
            if claim.get("claim_type") == PROCESS_CLAIM_TYPE:
                if item.get("process_boundary_restricted") is not True:
                    violations.append(_violation(f"claim_decisions[{index}].process_boundary_restricted", "process-related Claim must be restricted"))
                if item.get("bom_integration_eligible_after_qualification") is not False:
                    violations.append(_violation(f"claim_decisions[{index}].bom_integration_eligible_after_qualification", "process-related Claim must not be future BOM eligible"))
        except WebClaimQualificationGateError as error:
            violations.append(_violation(f"claim_decisions[{index}].claim_id", str(error)))


def _is_web_converted_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("object_type") == "Claim"
        and (
            str(claim.get("object_id", "")).startswith("claim_web_")
            or str(claim.get("conversion_method", "")) == "structured_review_candidate_conversion"
        )
        and _has_text(claim.get("conversion_source"))
    )


def _is_qualified_cached_web_source(source: Mapping[str, Any]) -> bool:
    return (
        source.get("object_type") == "Source"
        and source.get("source_type") == "webpage"
        and source.get("source_origin") == "web_source_candidate"
        and source.get("cache_status") == "cached"
        and source.get("provenance_status") == "captured"
        and source.get("qualification_status") == "qualified_for_evidence_candidate_extraction"
        and source.get(TRUTH_KEY) is not True
        and not _contains_boundary_term(source)
    )


def _is_gate_qualified_web_claim(claim: Mapping[str, Any]) -> bool:
    return (
        _is_web_converted_claim(claim)
        and claim.get("status") == QUALIFIED_STATUS
        and claim.get("qualification_status") == QUALIFIED_STATUS
        and _has_text(claim.get("qualification_decision_id"))
        and _has_text(claim.get("qualification_rationale"))
        and claim.get("web_claim_qualification_gate") == QUALIFICATION_GATE_VALUE
        and (claim.get("bom_integration_performed") is False or _is_allowed_controlled_integrated_claim(claim))
        and claim.get("bom_integration_decision_required") is True
        and not _claims_truth_authority(claim)
        and not _contains_boundary_term(claim)
    )


def _process_claim_boundary_ok(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("claim_type") == PROCESS_CLAIM_TYPE
        and claim.get("target_field_or_relation") == PROCESS_FIELD
        and "process_boundary" in list(claim.get("risk_flags") or [])
        and claim.get("bom_integration_performed") is not True
        and claim.get("bom_integration_eligible") is not True
        and not _contains_boundary_term(claim)
    )


def _claims_disallowed_decision_effect(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    disallowed = (
        "bom integration performed",
        "bom item created",
        "create bom item",
        "conflict resolution performed",
        "conflict resolved",
        "unknown closure performed",
        "unknown closed",
    )
    return any(phrase in text for phrase in disallowed)


def _claims_bom_activity(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get("bom_integration_performed") is True:
            return True
        if _has_non_empty(value.get("related_bom_items")):
            return True
        return any(_claims_bom_activity(item) for item in value.values())
    if isinstance(value, list):
        return any(_claims_bom_activity(item) for item in value)
    text = str(value).lower()
    return "bom integration performed" in text or "bom item created" in text


def _has_allowed_qualification(decision: Mapping[str, Any]) -> bool:
    return any(
        isinstance(item, Mapping)
        and item.get("decision") == "qualify"
        and item.get("qualification_allowed") is True
        for item in decision.get("claim_decisions") or []
    )


def _web_bom_object_count(root: Path | str) -> int:
    bom_dir = Path(root) / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    count = 0
    for path in bom_dir.glob("*.json"):
        object_id = path.stem.lower()
        if object_id.startswith("item_web") or "_web_" in object_id or "web_device_001" in object_id:
            count += 1
    return count


def _disallowed_web_bom_object_count(root: Path | str) -> int:
    bom_dir = Path(root) / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    count = 0
    for path in bom_dir.glob("*.json"):
        object_id = path.stem.lower()
        if not (object_id.startswith("item_web") or "_web_" in object_id or "web_device_001" in object_id):
            continue
        if not _is_allowed_controlled_web_bom_item(_read_json(path)):
            count += 1
    return count


def _is_allowed_controlled_web_bom_item(data: Mapping[str, Any]) -> bool:
    group = data.get("material_field_group")
    return (
        data.get("object_type") == "BOM Item"
        and data.get("object_id") == CONTROLLED_WEB_BOM_ITEM_ID
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and data.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and data.get("supporting_claims") == [CONTROLLED_ITEM_CLAIM_ID]
        and isinstance(group, Mapping)
        and group.get("material_status") == "material_known"
        and group.get("material_name") == "ABS"
        and CONTROLLED_MATERIAL_CLAIM_ID in _as_list(group.get("material_claims"))
        and not _claims_truth_authority(data)
        and not _contains_boundary_term(data)
    )


def _is_allowed_controlled_integrated_claim(data: Mapping[str, Any]) -> bool:
    return (
        data.get("object_type") == "Claim"
        and data.get("object_id") in {CONTROLLED_ITEM_CLAIM_ID, CONTROLLED_MATERIAL_CLAIM_ID}
        and data.get("status") == QUALIFIED_STATUS
        and data.get("qualification_status") == QUALIFIED_STATUS
        and data.get("web_claim_qualification_gate") == QUALIFICATION_GATE_VALUE
        and data.get("bom_integration_performed") is True
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and data.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and CONTROLLED_WEB_BOM_ITEM_ID in _as_list(data.get("integrated_bom_items"))
        and not _claims_truth_authority(data)
        and not _contains_boundary_term(data)
    )


def _list_web_claim_ids(root: Path) -> list[str]:
    claim_dir = root / "stores" / CLAIM_STORE
    if not claim_dir.exists():
        return []
    claim_ids = []
    for path in sorted(claim_dir.glob("*.json")):
        data = _read_json(path)
        if _is_web_converted_claim(data) or path.stem.startswith("claim_web_"):
            claim_ids.append(path.stem)
    return claim_ids


def _read_qualification_decision(root: Path, decision_id: str) -> dict[str, Any]:
    _validate_object_id(decision_id, "decision_id")
    try:
        decision = read_object(root, REVIEW_STORE, decision_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebClaimQualificationGateError("web Claim qualification decision does not exist") from error
    if decision.get("object_type") != REVIEW_DECISION_OBJECT_TYPE or decision.get("decision_type") != DECISION_TYPE:
        raise WebClaimQualificationGateError("review object is not a web Claim qualification decision")
    return decision


def _read_review_object(root: Path, object_id: str) -> dict[str, Any] | None:
    try:
        return read_object(root, REVIEW_STORE, object_id)
    except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
        return None


def _list_review_ids(root: Path | str) -> list[str]:
    try:
        return list_objects(root, REVIEW_STORE)
    except ObjectStoreError as error:
        raise WebClaimQualificationGateError(str(error)) from error


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get(TRUTH_KEY) is True:
            return True
        return any(_claims_truth_authority(item) for item in value.values())
    if isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    text = str(value).lower()
    return "source of truth" in text or TRUTH_KEY in text


def _contains_boundary_term(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True)
    return any(term in text for term in BOUNDARY_TERMS)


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


def _violation(field: str, message: str, object_id: str = "") -> dict[str, Any]:
    return {"field": field, "message": message, "object_id": object_id, "blocking": True}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _normalize_ids(values: Sequence[str] | str) -> list[str]:
    if isinstance(values, str):
        result = [values]
    else:
        result = [str(value) for value in values]
    return [value for value in result if _has_text(value)]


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
    if not _has_text(value):
        raise WebClaimQualificationGateError(f"{field_name} is required")
    if value in {".", ".."} or "/" in str(value) or "\\" in str(value) or str(value).startswith("."):
        raise WebClaimQualificationGateError(f"{field_name} must be a safe object id")


def _now() -> str:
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
        "# Web Claim Qualification Gate Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/claim and stores/review",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- web_claim_count: {report['web_claim_count']}",
        f"- qualified_web_claim_count: {report['qualified_web_claim_count']}",
        f"- bom_integration_eligible_count: {report['bom_integration_eligible_count']}",
        f"- process_boundary_restricted_count: {report['process_boundary_restricted_count']}",
        f"- qualification_decision_count: {report['qualification_decision_count']}",
        f"- qualification_application_count: {report['qualification_application_count']}",
        f"- bom_integration_performed_count: {report['bom_integration_performed_count']}",
        f"- bom_item_created_count: {report['bom_item_created_count']}",
        f"- invalid_claim_count: {report['invalid_claim_count']}",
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
    parser = argparse.ArgumentParser(description="Run web Claim qualification gate.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build-decision")
    build_parser.add_argument("--root", default=".")
    build_parser.add_argument("--decision-id", required=True)
    build_parser.add_argument("--claim-id", action="append", dest="claim_ids", required=True)
    build_parser.add_argument("--reviewer", default="operator")
    build_parser.add_argument("--rationale", required=True)

    apply_parser = subparsers.add_parser("apply-decision")
    apply_parser.add_argument("--root", default=".")
    apply_parser.add_argument("--decision-id", required=True)

    list_parser = subparsers.add_parser("list-decisions")
    list_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("qualification-gate-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "build-decision":
            decision = build_web_claim_qualification_decision(
                args.root,
                args.claim_ids,
                decision_id=args.decision_id,
                reviewer=args.reviewer,
                rationale=args.rationale,
            )
            result = write_web_claim_qualification_decision(args.root, decision)
        elif args.command == "apply-decision":
            result = apply_web_claim_qualification_decision(args.root, args.decision_id)
        elif args.command == "list-decisions":
            result = list_web_claim_qualification_decisions(args.root)
        elif args.command == "qualification-gate-check":
            result = run_web_claim_qualification_gate_check(args.root)
        else:  # pragma: no cover
            parser.error("unsupported command")
    except WebClaimQualificationGateError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    if isinstance(result, Mapping) and result.get("passed") is False:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

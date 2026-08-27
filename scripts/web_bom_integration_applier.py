"""Apply a controlled reviewed web BOM integration decision."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.bom_integrator import BomIntegratorError, validate_bom_item_object
from scripts.claim_creator import ClaimCreatorError, validate_claim_object
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.view_generator import ViewGeneratorError, generate_views
from scripts.web_bom_integration_gate import (
    build_web_bom_integration_dry_run_plan,
    validate_web_claim_bom_eligibility,
)
from scripts.web_claim_candidate_generator import PROCESS_CLAIM_TYPE, PROCESS_FIELD


REVIEW_STORE = "review"
BOM_STORE = "bom"
CLAIM_STORE = "claim"
EVIDENCE_STORE = "evidence"
SOURCE_STORE = "source"
REVIEW_DECISION_OBJECT_TYPE = "Review Decision"
REVIEW_APPLICATION_OBJECT_TYPE = "Review Application"
DECISION_TYPE = "web_bom_integration_decision"
DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
BOM_ITEM_ID = "item_web_device_001_housing"
ITEM_CLAIM_ID = "claim_web_device_001_housing_exists"
MATERIAL_CLAIM_ID = "claim_web_device_001_housing_material_abs"
PROCESS_CLAIM_ID = "claim_web_device_001_source_explicit_process_related"
REPORT_JSON = "web_bom_integration_application_report.json"
REPORT_MD = "web_bom_integration_application_report.md"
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
DIRECT_SUPPORT_FIELDS = ("evidence", "evidence_refs", "supporting_evidence", "source_evidence", "raw_evidence")


class WebBomIntegrationApplierError(ValueError):
    """Raised when controlled web BOM integration violates Step 39B boundaries."""


def load_web_bom_dry_run_plan(root: Path | str) -> dict[str, Any]:
    """Load or build the current web BOM integration dry-run plan."""
    root_path = Path(root)
    report_path = root_path / "views" / "web_bom_integration_gate_report.json"
    if report_path.is_file():
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            plans = report.get("dry_run_bom_item_plans")
            if isinstance(plans, list):
                return {
                    "object_type": "Web BOM Integration Dry-run Plan",
                    "status": "dry_run_only",
                    "dry_run_only": True,
                    "dry_run_bom_item_plans": plans,
                    "excluded_claims": report.get("excluded_claims", []),
                    "actual_web_bom_object_count": report.get("actual_web_bom_object_count", 0),
                }
        except (OSError, json.JSONDecodeError):
            pass
    return build_web_bom_integration_dry_run_plan(root_path)


def build_web_bom_integration_decision(
    root: Path | str,
    decision_id: str | None = None,
    reviewer: str = "operator",
    rationale: str | None = None,
) -> dict[str, Any]:
    """Build the controlled Step 39B BOM integration decision."""
    plan = load_web_bom_dry_run_plan(root)
    item_plan = _select_controlled_item_plan(plan)
    resolved_id = decision_id or DECISION_ID
    _validate_object_id(resolved_id, "decision_id")
    decision_rationale = rationale or "Qualified web item and material Claims passed the dry-run gate and are approved for controlled BOM integration."
    return {
        "object_type": REVIEW_DECISION_OBJECT_TYPE,
        "object_id": resolved_id,
        "decision_type": DECISION_TYPE,
        "status": "decision_recorded",
        "reviewer": reviewer or "operator",
        "decided_at": _now(),
        "decision_rationale": decision_rationale,
        "dry_run_report_id": "web_bom_integration_gate_report",
        "proposed_bom_item_id": str(item_plan.get("proposed_bom_item_id", BOM_ITEM_ID)),
        "item_claim_id": ITEM_CLAIM_ID,
        "material_claim_id": MATERIAL_CLAIM_ID,
        "excluded_claim_ids": [PROCESS_CLAIM_ID],
        "bom_integration_authorized": True,
        "boundary_checks": {
            "qualified_claims_required": True,
            "claim_support_required": True,
            "direct_evidence_to_bom_blocked": True,
            "candidate_support_blocked": True,
            "process_claims_excluded": True,
            "material_from_claim_support": True,
            "generated_view_not_truth": True,
        },
        "audit_events": [],
        "notes": "Controlled Step 39B decision authorizes one reviewed web-derived BOM Item from qualified Claims only.",
    }


def validate_web_bom_integration_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a controlled web BOM integration decision."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(decision, Mapping):
        return _validation_report([_violation("decision", "decision must be an object")], warnings)
    for field in (
        "object_type",
        "object_id",
        "decision_type",
        "status",
        "reviewer",
        "decided_at",
        "decision_rationale",
        "dry_run_report_id",
        "proposed_bom_item_id",
        "item_claim_id",
        "material_claim_id",
        "excluded_claim_ids",
        "bom_integration_authorized",
        "boundary_checks",
        "audit_events",
        "notes",
    ):
        if field not in decision:
            violations.append(_violation(field, "required decision field is missing"))
    if decision.get("object_type") != REVIEW_DECISION_OBJECT_TYPE:
        violations.append(_violation("object_type", "object type must be Review Decision"))
    if decision.get("decision_type") != DECISION_TYPE:
        violations.append(_violation("decision_type", "decision type must be web BOM integration decision"))
    if decision.get("status") != "decision_recorded":
        violations.append(_violation("status", "decision status must remain decision_recorded"))
    if not _has_text(decision.get("reviewer")):
        violations.append(_violation("reviewer", "reviewer is required"))
    if not _has_text(decision.get("decision_rationale")):
        violations.append(_violation("decision_rationale", "decision rationale is required"))
    if decision.get("bom_integration_authorized") is not True:
        violations.append(_violation("bom_integration_authorized", "explicit authorization is required"))
    if decision.get("proposed_bom_item_id") != BOM_ITEM_ID:
        violations.append(_violation("proposed_bom_item_id", "only the controlled web fixture item may be integrated"))
    if _claims_truth_authority(decision):
        violations.append(_violation("truth_authority", "decision must not claim truth authority"))
    if _contains_boundary_term(decision):
        violations.append(_violation("policy_boundary", "decision contains a disallowed boundary marker"))
    if _has_direct_evidence_support(decision):
        violations.append(_violation("support_boundary", "decision must not use direct Evidence as BOM support"))
    if any(str(item).startswith("evidence_") for item in _as_list(decision.get("supporting_claims"))):
        violations.append(_violation("support_boundary", "decision supporting_claims must contain Claim ids only"))
    if _contains_candidate_id(decision):
        violations.append(_violation("candidate_boundary", "decision must not use candidate ids as BOM support"))

    item_claim_id = str(decision.get("item_claim_id", ""))
    material_claim_id = str(decision.get("material_claim_id", ""))
    for claim_id, expected in ((item_claim_id, "item"), (material_claim_id, "material")):
        eligibility = validate_web_claim_bom_eligibility(root_path, claim_id) if claim_id else {"passed": False, "eligible": False, "violations": []}
        if not eligibility.get("eligible"):
            violations.append(_violation(f"{expected}_claim_id", "Claim is not eligible for controlled BOM integration", claim_id))
    for claim_id in _as_list(decision.get("excluded_claim_ids")):
        try:
            claim = read_object(root_path, CLAIM_STORE, str(claim_id))
            validate_claim_object(root_path, claim)
        except (FileNotFoundError, ObjectStoreError, ClaimCreatorError) as error:
            violations.append(_violation("excluded_claim_ids", str(error), str(claim_id)))
            continue
        if claim.get("claim_type") == PROCESS_CLAIM_TYPE:
            if claim.get("bom_integration_eligible") is not False:
                violations.append(_violation("process_boundary", "process-related Claim must remain excluded", str(claim_id)))
            if claim.get("target_field_or_relation") != PROCESS_FIELD:
                violations.append(_violation("process_boundary", "process-related Claim must keep safe target field", str(claim_id)))
        elif claim.get("bom_integration_eligible") is False:
            warnings.append(_violation("excluded_claim_ids", "non-process Claim is excluded from controlled integration", str(claim_id)))
    return _validation_report(_sanitize_issues(violations), _sanitize_issues(warnings))


def write_web_bom_integration_decision(root: Path | str, decision: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and write the controlled web BOM integration decision."""
    root_path = Path(root)
    validation = validate_web_bom_integration_decision(root_path, decision)
    if not validation["passed"]:
        raise WebBomIntegrationApplierError("web BOM integration decision validation failed")
    decision_id = str(decision["object_id"])
    existing = _read_store(root_path, REVIEW_STORE, decision_id)
    if existing:
        existing_validation = validate_web_bom_integration_decision(root_path, existing)
        if not existing_validation["passed"]:
            raise WebBomIntegrationApplierError("existing web BOM integration decision is invalid")
        return existing
    audit_id, ordering = _next_audit_id(root_path, f"{decision_id}_created")
    data = dict(decision)
    data["audit_events"] = list(data.get("audit_events") or []) + [audit_id]
    try:
        created = create_object(root_path, REVIEW_STORE, decision_id, data)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": decision_id,
                "audited_object_type": REVIEW_DECISION_OBJECT_TYPE,
                "event": "web_bom_integration_decision_created",
                "prior_state": {"object_id": decision_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_bom_integration_applier",
                "reason": "Controlled web BOM integration decision was recorded before BOM Item creation.",
                "ordering_information": ordering,
                "component": "web_bom_integration_applier",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebBomIntegrationApplierError(str(error)) from error
    return created


def apply_web_bom_integration_decision(root: Path | str, decision_id: str) -> dict[str, Any]:
    """Apply the controlled reviewed web BOM integration decision."""
    root_path = Path(root)
    decision = _read_required_review(root_path, decision_id)
    validation = validate_web_bom_integration_decision(root_path, decision)
    if not validation["passed"]:
        raise WebBomIntegrationApplierError("web BOM integration decision validation failed")
    existing = _read_store(root_path, REVIEW_STORE, APPLICATION_ID)
    if existing:
        output_validation = validate_web_bom_integration_outputs(root_path, existing)
        if not output_validation["passed"]:
            raise WebBomIntegrationApplierError("existing web BOM integration application is invalid")
        generate_views(root_path)
        return existing

    plan = load_web_bom_dry_run_plan(root_path)
    item_plan = _select_controlled_item_plan(plan)
    created_item = create_web_bom_item_from_decision(root_path, decision, item_plan)
    integrated_claims = update_claim_bom_integration_metadata(root_path, [ITEM_CLAIM_ID, MATERIAL_CLAIM_ID], APPLICATION_ID)
    excluded_claims = _mark_process_claim_excluded(root_path, [PROCESS_CLAIM_ID], APPLICATION_ID, str(decision["object_id"]))
    application = {
        "object_type": REVIEW_APPLICATION_OBJECT_TYPE,
        "object_id": APPLICATION_ID,
        "status": "applied",
        "bom_integration_decision_id": str(decision["object_id"]),
        "created_bom_items": [str(created_item["object_id"])],
        "integrated_claims": integrated_claims,
        "excluded_claims": excluded_claims,
        "material_claims_applied": [MATERIAL_CLAIM_ID],
        "process_claims_excluded": [PROCESS_CLAIM_ID],
        "direct_evidence_to_bom_performed": False,
        "conflict_resolution_performed": False,
        "unknown_closure_performed": False,
        "boundary_checks": {
            "claim_support_required": True,
            "direct_evidence_to_bom_blocked": True,
            "process_claims_excluded": True,
            "material_claim_applied": True,
        },
        "warnings": [],
        "blocking_issues": [],
        "audit_events": [],
    }
    output_validation = validate_web_bom_integration_outputs(root_path, application)
    if not output_validation["passed"]:
        raise WebBomIntegrationApplierError("web BOM integration output validation failed")
    audit_id, ordering = _next_audit_id(root_path, f"{APPLICATION_ID}_created")
    application["audit_events"] = [audit_id]
    try:
        created_application = create_object(root_path, REVIEW_STORE, APPLICATION_ID, application)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": APPLICATION_ID,
                "audited_object_type": REVIEW_APPLICATION_OBJECT_TYPE,
                "event": "web_bom_integration_application_created",
                "prior_state": {"object_id": APPLICATION_ID, "status": "not_created"},
                "resulting_state": created_application,
                "trigger": "web_bom_integration_applier",
                "reason": "Controlled web BOM integration decision was applied to create one Claim-supported BOM Item.",
                "ordering_information": ordering,
                "component": "web_bom_integration_applier",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebBomIntegrationApplierError(str(error)) from error
    try:
        generate_views(root_path)
    except ViewGeneratorError as error:
        raise WebBomIntegrationApplierError(str(error)) from error
    return created_application


def create_web_bom_item_from_decision(root: Path | str, decision: Mapping[str, Any], proposed_plan: Mapping[str, Any]) -> dict[str, Any]:
    """Create the single controlled web-derived BOM Item from qualified Claims."""
    root_path = Path(root)
    existing = _read_store(root_path, BOM_STORE, BOM_ITEM_ID)
    if existing:
        output = _validate_controlled_web_bom_item(root_path, existing)
        if not output["passed"]:
            raise WebBomIntegrationApplierError("existing controlled web BOM Item is invalid")
        return existing
    material_group = _material_group_from_plan(root_path, proposed_plan)
    material_unknown = material_group["material_unknown"]
    item = {
        "object_type": "BOM Item",
        "object_id": BOM_ITEM_ID,
        "status": "candidate",
        "bom_item_identity": BOM_ITEM_ID,
        "item_name": "housing",
        "item_role": str(proposed_plan.get("proposed_item_role") or "enclosure_component"),
        "structural_type": "Component",
        "derivation_mode": "web_claim_integrated",
        "applicability": "unknown",
        "supporting_claims": [ITEM_CLAIM_ID],
        "quantity": None,
        "parent_item": None,
        "material_unknown": material_unknown,
        "material_field_group": material_group,
        "material_claims": [MATERIAL_CLAIM_ID],
        "material_evidence": list(material_group.get("material_evidence") or []),
        "material_review": [],
        "unknown_values": [],
        "conflict_links": [],
        "gap_links": [],
        "human_review_decisions": [str(decision["object_id"])],
        "candidate_lifecycle": [],
        "audit_references": [],
        "bom_integration_decision_id": str(decision["object_id"]),
        "bom_integration_application_id": APPLICATION_ID,
        "source_family": "web_controlled_fixture",
        "web_source_ids": ["source_web_device_001_manual"],
        "web_bom_integration_gate": "reviewed_controlled_fixture",
    }
    try:
        validated = validate_bom_item_object(root_path, item)
        audit_id, ordering = _next_audit_id(root_path, f"{BOM_ITEM_ID}_created")
        validated["audit_references"] = list(validated.get("audit_references") or []) + [audit_id]
        created = create_object(root_path, BOM_STORE, BOM_ITEM_ID, validated)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": BOM_ITEM_ID,
                "audited_object_type": "BOM Item",
                "event": "web_bom_item_created",
                "prior_state": {"object_id": BOM_ITEM_ID, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_bom_integration_applier",
                "reason": "Controlled web-derived BOM Item was created from qualified item Claim support.",
                "ordering_information": ordering,
                "component": "web_bom_integration_applier",
            },
        )
    except (BomIntegratorError, ObjectStoreError, AuditRecorderError) as error:
        raise WebBomIntegrationApplierError(str(error)) from error
    return created


def update_claim_bom_integration_metadata(root: Path | str, claim_ids: Sequence[str], application_id: str) -> list[str]:
    """Mark eligible item/material Claims as used by the controlled BOM application."""
    root_path = Path(root)
    updated_ids = []
    for claim_id in _normalize_ids(claim_ids):
        claim = _read_required_claim(root_path, claim_id)
        if claim.get("bom_integration_performed") is True and BOM_ITEM_ID in _as_list(claim.get("integrated_bom_items")):
            updated_ids.append(claim_id)
            continue
        eligibility = validate_web_claim_bom_eligibility(root_path, claim_id)
        if not eligibility.get("eligible"):
            raise WebBomIntegrationApplierError("Claim is not eligible for controlled BOM integration metadata")
        history = list(claim.get("bom_integration_history") or [])
        audit_id, ordering = _next_audit_id(root_path, f"{claim_id}_bom_metadata_updated")
        updated = dict(claim)
        related = list(updated.get("related_bom_items") or [])
        if BOM_ITEM_ID not in related:
            related.append(BOM_ITEM_ID)
        integrated_items = list(updated.get("integrated_bom_items") or [])
        if BOM_ITEM_ID not in integrated_items:
            integrated_items.append(BOM_ITEM_ID)
        updated.update(
            {
                "bom_integration_performed": True,
                "bom_integration_application_id": application_id,
                "bom_integration_decision_id": DECISION_ID,
                "integrated_bom_items": integrated_items,
                "related_bom_items": related,
                "bom_integration_history": history
                + [
                    {
                        "decision_id": DECISION_ID,
                        "application_id": application_id,
                        "claim_id": claim_id,
                        "resulting_bom_item": BOM_ITEM_ID,
                        "integration_performed": True,
                        "decided_at": _now(),
                    }
                ],
            }
        )
        audit_events = list(updated.get("audit_events") or [])
        audit_events.append(audit_id)
        updated["audit_events"] = audit_events
        try:
            validated = validate_claim_object(root_path, updated)
            created = create_object(root_path, CLAIM_STORE, claim_id, validated)
            append_audit_event(
                root_path,
                {
                    "object_type": "Audit Event",
                    "object_id": audit_id,
                    "status": "recorded",
                    "audited_object": claim_id,
                    "audited_object_type": "Claim",
                    "event": "web_claim_bom_integration_metadata_updated",
                    "prior_state": claim,
                    "resulting_state": created,
                    "trigger": "web_bom_integration_applier",
                    "reason": "Eligible web Claim was marked as integrated by the controlled BOM integration application.",
                    "ordering_information": ordering,
                    "component": "web_bom_integration_applier",
                },
            )
        except (ClaimCreatorError, ObjectStoreError, AuditRecorderError) as error:
            raise WebBomIntegrationApplierError(str(error)) from error
        updated_ids.append(claim_id)
    return updated_ids


def validate_web_bom_integration_outputs(root: Path | str, application_result: Mapping[str, Any]) -> dict[str, Any]:
    """Validate controlled web BOM integration outputs."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(application_result, Mapping):
        return _validation_report([_violation("application", "application must be an object")], warnings)
    for field in (
        "object_type",
        "object_id",
        "bom_integration_decision_id",
        "status",
        "created_bom_items",
        "integrated_claims",
        "excluded_claims",
        "material_claims_applied",
        "process_claims_excluded",
        "direct_evidence_to_bom_performed",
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
        violations.append(_violation("status", "application must be applied"))
    for field in ("direct_evidence_to_bom_performed", "conflict_resolution_performed", "unknown_closure_performed"):
        if application_result.get(field) is not False:
            violations.append(_violation(field, "application must not perform this action"))
    if _claims_truth_authority(application_result):
        violations.append(_violation("truth_authority", "application must not claim truth authority"))
    if _contains_boundary_term(application_result):
        violations.append(_violation("policy_boundary", "application contains a disallowed boundary marker"))

    for item_id in _as_list(application_result.get("created_bom_items")):
        if str(item_id) != BOM_ITEM_ID:
            violations.append(_violation("created_bom_items", "only the controlled web BOM Item may be created", str(item_id)))
            continue
        item = _read_store(root_path, BOM_STORE, str(item_id))
        if not item:
            violations.append(_violation("created_bom_items", "created BOM Item is missing", str(item_id)))
            continue
        item_validation = _validate_controlled_web_bom_item(root_path, item)
        violations.extend(item_validation.get("violations", []))

    for claim_id in _as_list(application_result.get("integrated_claims")):
        claim = _read_store(root_path, CLAIM_STORE, str(claim_id))
        if not claim:
            violations.append(_violation("integrated_claims", "integrated Claim is missing", str(claim_id)))
            continue
        if claim.get("bom_integration_performed") is not True:
            violations.append(_violation("integrated_claims", "integrated Claim metadata was not marked", str(claim_id)))
        if claim.get("bom_integration_application_id") != APPLICATION_ID:
            violations.append(_violation("integrated_claims", "integrated Claim must reference controlled application", str(claim_id)))
        if str(claim_id) == PROCESS_CLAIM_ID:
            violations.append(_violation("process_boundary", "process-related Claim must not be integrated", str(claim_id)))

    process_claim = _read_store(root_path, CLAIM_STORE, PROCESS_CLAIM_ID)
    if process_claim:
        if process_claim.get("bom_integration_performed") is not False:
            violations.append(_violation("process_boundary", "process-related Claim must remain excluded", PROCESS_CLAIM_ID))
        if process_claim.get("bom_integration_eligible") is not False:
            violations.append(_violation("process_boundary", "process-related Claim must not be integration eligible", PROCESS_CLAIM_ID))
        if process_claim.get("process_boundary_restricted") is not True:
            violations.append(_violation("process_boundary", "process-related Claim must remain boundary restricted", PROCESS_CLAIM_ID))

    if _web_conflict_or_unknown_count(root_path):
        violations.append(_violation("web_uncertainty_boundary", "controlled application must not create web Conflict, Unknown, or Gap objects"))
    return _validation_report(_sanitize_issues(violations), _sanitize_issues(warnings))


def run_web_bom_integration_application_check(root: Path | str) -> dict[str, Any]:
    """Validate Step 39B controlled web BOM integration outputs and write report."""
    root_path = Path(root)
    decision_count = 0
    application_count = 0
    created_items: list[str] = []
    integrated_claims: list[str] = []
    material_claims_applied: list[str] = []
    process_claims_excluded: list[str] = []
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    for review_id in _list_review_ids(root_path):
        data = _read_store(root_path, REVIEW_STORE, review_id)
        if not data:
            continue
        if data.get("object_type") == REVIEW_DECISION_OBJECT_TYPE and data.get("decision_type") == DECISION_TYPE:
            decision_count += 1
            result = validate_web_bom_integration_decision(root_path, data)
            if not result["passed"]:
                violations.extend(dict(item, object_id=review_id) for item in result.get("violations", []))
        elif data.get("object_type") == REVIEW_APPLICATION_OBJECT_TYPE and str(data.get("object_id", "")).startswith("web_bom_integration_application_"):
            application_count += 1
            result = validate_web_bom_integration_outputs(root_path, data)
            if not result["passed"]:
                violations.extend(dict(item, object_id=review_id) for item in result.get("violations", []))
            created_items.extend(str(item) for item in _as_list(data.get("created_bom_items")))
            integrated_claims.extend(str(item) for item in _as_list(data.get("integrated_claims")))
            material_claims_applied.extend(str(item) for item in _as_list(data.get("material_claims_applied")))
            process_claims_excluded.extend(str(item) for item in _as_list(data.get("process_claims_excluded")))

    web_bom_items = _web_bom_items(root_path)
    for item in web_bom_items:
        item_result = _validate_controlled_web_bom_item(root_path, item)
        if not item_result["passed"]:
            violations.extend(item_result["violations"])
    direct_count = sum(1 for item in web_bom_items if _has_direct_evidence_support(item))
    process_boundary_count = sum(1 for item in web_bom_items if _maps_process_claim_into_item(item))
    truth_count = sum(1 for item in web_bom_items if _claims_truth_authority(item))
    known_count = sum(1 for item in web_bom_items if _material_status(item) == "material_known")
    conflict_count = sum(1 for item in web_bom_items if _material_status(item) == "material_conflict")
    unknown_gap_count = _web_conflict_or_unknown_count(root_path)
    integrated_claim_count = len({claim_id for claim_id in integrated_claims if claim_id})
    passed = not violations and direct_count == 0 and process_boundary_count == 0 and truth_count == 0
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "bom_integration_decision_count": decision_count,
        "bom_integration_application_count": application_count,
        "created_web_bom_item_count": len(web_bom_items),
        "created_web_bom_items": [str(item.get("object_id")) for item in web_bom_items],
        "integrated_claim_count": integrated_claim_count,
        "material_claim_applied_count": len(set(material_claims_applied)),
        "process_claim_excluded_count": len(set(process_claims_excluded)),
        "direct_evidence_to_bom_violation_count": direct_count,
        "process_boundary_violation_count": process_boundary_count,
        "source_of_truth_violation_count": truth_count,
        "material_known_count": known_count,
        "material_conflict_count": conflict_count,
        "unknown_gap_created_count": unknown_gap_count,
        "warnings": _sanitize_issues(warnings),
        "blocking_issues": [
            {
                "rule": item.get("field", "web_bom_integration_application"),
                "message": item.get("message", "web BOM integration application validation failed"),
                "object_id": item.get("object_id", ""),
                "blocking": True,
            }
            for item in _sanitize_issues(violations)
        ],
        "limitations": [
            "Step 39B creates one controlled web-derived BOM Item only.",
            "Generated views remain summaries and are not source of truth.",
            "Broader web-derived BOM integration remains deferred.",
        ],
        "next_recommended_step": "Codex Step 40 - Manual Web-assisted E2E Demo Closure",
    }
    if direct_count or process_boundary_count or truth_count:
        report["passed"] = False
        report["status"] = "failed"
    return write_web_bom_integration_application_report(root_path, report)


def write_web_bom_integration_application_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Step 39B reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_bom_integration_application_report_check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_bom_integration_application_report",
                "audited_object_type": "Web BOM Integration Application Report",
                "event": "web_bom_integration_application_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "created_web_bom_item_count": report_data["created_web_bom_item_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_bom_integration_applier",
                "reason": "Controlled web BOM integration application outputs were checked.",
                "ordering_information": ordering,
                "component": "web_bom_integration_applier",
            },
        )
    except AuditRecorderError as error:
        raise WebBomIntegrationApplierError(str(error)) from error
    return report_data


def _mark_process_claim_excluded(root: Path, claim_ids: Sequence[str], application_id: str, decision_id: str) -> list[str]:
    excluded = []
    for claim_id in _normalize_ids(claim_ids):
        claim = _read_required_claim(root, claim_id)
        if claim.get("bom_integration_performed") is not False:
            raise WebBomIntegrationApplierError("process-related Claim cannot already be integrated")
        if claim.get("bom_integration_eligible") is not False:
            raise WebBomIntegrationApplierError("process-related Claim must be ineligible for BOM integration")
        history = list(claim.get("bom_integration_exclusion_history") or [])
        if any(item.get("application_id") == application_id for item in history if isinstance(item, Mapping)):
            excluded.append(claim_id)
            continue
        audit_id, ordering = _next_audit_id(root, f"{claim_id}_bom_exclusion_recorded")
        updated = dict(claim)
        updated["bom_integration_performed"] = False
        updated["bom_integration_eligible"] = False
        updated["process_boundary_restricted"] = True
        updated["bom_integration_exclusion_note"] = "Explicitly excluded from controlled web BOM integration."
        updated["bom_integration_exclusion_history"] = history + [
            {
                "decision_id": decision_id,
                "application_id": application_id,
                "claim_id": claim_id,
                "excluded_from_bom_integration": True,
                "reason": "Process-related source wording is preserved as a normal Claim only.",
                "decided_at": _now(),
            }
        ]
        audit_events = list(updated.get("audit_events") or [])
        audit_events.append(audit_id)
        updated["audit_events"] = audit_events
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
                    "event": "web_process_claim_bom_exclusion_recorded",
                    "prior_state": claim,
                    "resulting_state": created,
                    "trigger": "web_bom_integration_applier",
                    "reason": "Process-related web Claim was explicitly excluded from BOM integration.",
                    "ordering_information": ordering,
                    "component": "web_bom_integration_applier",
                },
            )
        except (ClaimCreatorError, ObjectStoreError, AuditRecorderError) as error:
            raise WebBomIntegrationApplierError(str(error)) from error
        excluded.append(claim_id)
    return excluded


def _material_group_from_plan(root: Path, proposed_plan: Mapping[str, Any]) -> dict[str, Any]:
    group = dict(proposed_plan.get("proposed_material_field_group") or {})
    material_claims = [MATERIAL_CLAIM_ID]
    material_evidence = _material_evidence_ids(root, MATERIAL_CLAIM_ID)
    if group.get("material_name") != "ABS":
        raise WebBomIntegrationApplierError("controlled material Claim must provide ABS")
    return {
        "material_status": "material_known",
        "material_name": "ABS",
        "material_claims": material_claims,
        "material_evidence": material_evidence,
        "material_grade": {"status": "unknown", "unknown_reason": "not stated by material support"},
        "material_composition": {"status": "unknown", "unknown_reason": "not stated by material support"},
        "material_category": {"status": "unknown", "unknown_reason": "not stated by material support"},
        "coating_surface_finish": {"status": "unknown", "unknown_reason": "not stated by material support"},
        "material_applicability": "unknown",
        "material_confidence": None,
        "material_review": [],
        "material_conflicts": [],
        "material_gaps": [],
        "material_unknown": {
            "status": "closed unknown",
            "unknown_reason": "material known from support",
            "unknown_target": "material field group",
            "affected_fields": [],
        },
    }


def _material_evidence_ids(root: Path, claim_id: str) -> list[str]:
    claim = _read_required_claim(root, claim_id)
    evidence_ids = [str(item) for item in _as_list(claim.get("supporting_evidence")) if str(item)]
    if not evidence_ids:
        raise WebBomIntegrationApplierError("material Claim must include supporting Evidence")
    for evidence_id in evidence_ids:
        if "candidate" in evidence_id:
            raise WebBomIntegrationApplierError("material support must use Evidence objects")
        read_object(root, EVIDENCE_STORE, evidence_id)
    return sorted(set(evidence_ids))


def _select_controlled_item_plan(plan: Mapping[str, Any]) -> dict[str, Any]:
    for item_plan in _as_list(plan.get("dry_run_bom_item_plans")):
        if isinstance(item_plan, Mapping) and item_plan.get("proposed_bom_item_id") == BOM_ITEM_ID:
            return dict(item_plan)
    raise WebBomIntegrationApplierError("controlled dry-run BOM item plan is missing")


def _validate_controlled_web_bom_item(root: Path, item: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        validate_bom_item_object(root, item)
    except BomIntegratorError as error:
        violations.append(_violation("bom_item", str(error), str(item.get("object_id", ""))))
        return _validation_report(violations, warnings)
    if item.get("object_id") != BOM_ITEM_ID:
        violations.append(_violation("object_id", "only the controlled web BOM Item is allowed", str(item.get("object_id", ""))))
    if item.get("bom_integration_decision_id") != DECISION_ID:
        violations.append(_violation("bom_integration_decision_id", "BOM Item must reference controlled decision", BOM_ITEM_ID))
    if item.get("bom_integration_application_id") != APPLICATION_ID:
        violations.append(_violation("bom_integration_application_id", "BOM Item must reference controlled application", BOM_ITEM_ID))
    if item.get("supporting_claims") != [ITEM_CLAIM_ID]:
        violations.append(_violation("supporting_claims", "BOM Item must be supported by the item Claim only", BOM_ITEM_ID))
    if _has_direct_evidence_support(item):
        violations.append(_violation("support_boundary", "BOM Item must not directly link to Evidence", BOM_ITEM_ID))
    if _contains_candidate_id(item):
        violations.append(_violation("candidate_boundary", "BOM Item must not use candidate ids", BOM_ITEM_ID))
    if _maps_process_claim_into_item(item):
        violations.append(_violation("process_boundary", "process-related Claim must not map into BOM fields", BOM_ITEM_ID))
    if _claims_truth_authority(item):
        violations.append(_violation("truth_authority", "BOM Item must not claim truth authority", BOM_ITEM_ID))
    if _contains_boundary_term(item):
        violations.append(_violation("policy_boundary", "BOM Item contains a disallowed boundary marker", BOM_ITEM_ID))
    group = item.get("material_field_group")
    if not isinstance(group, Mapping):
        violations.append(_violation("material_field_group", "material field group is required", BOM_ITEM_ID))
    else:
        if group.get("material_status") != "material_known":
            violations.append(_violation("material_status", "material status must be known", BOM_ITEM_ID))
        if group.get("material_name") != "ABS":
            violations.append(_violation("material_name", "material name must be ABS from qualified material Claim", BOM_ITEM_ID))
        if MATERIAL_CLAIM_ID not in _as_list(group.get("material_claims")):
            violations.append(_violation("material_claims", "material Claim support is required", BOM_ITEM_ID))
        if "evidence_web_device_001_housing_material_abs" not in _as_list(group.get("material_evidence")):
            violations.append(_violation("material_evidence", "material Evidence support is required", BOM_ITEM_ID))
        if _material_value_known(group.get("material_grade")):
            violations.append(_violation("material_grade", "material grade must remain unknown", BOM_ITEM_ID))
        if _material_value_known(group.get("material_composition")):
            violations.append(_violation("material_composition", "material composition must remain unknown", BOM_ITEM_ID))
        if _as_list(group.get("material_conflicts")):
            violations.append(_violation("material_conflicts", "controlled fixture must not create material Conflict", BOM_ITEM_ID))
    return _validation_report(_sanitize_issues(violations), _sanitize_issues(warnings))


def _read_required_review(root: Path, object_id: str) -> dict[str, Any]:
    _validate_object_id(object_id, "review_id")
    try:
        return read_object(root, REVIEW_STORE, object_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebBomIntegrationApplierError("required review object is missing") from error


def _read_required_claim(root: Path, claim_id: str) -> dict[str, Any]:
    _validate_object_id(claim_id, "claim_id")
    try:
        claim = read_object(root, CLAIM_STORE, claim_id)
        return validate_claim_object(root, claim)
    except (FileNotFoundError, ObjectStoreError, ClaimCreatorError) as error:
        raise WebBomIntegrationApplierError("required Claim object is missing or invalid") from error


def _read_store(root: Path, store: str, object_id: str) -> dict[str, Any] | None:
    try:
        return read_object(root, store, object_id)
    except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
        return None


def _list_review_ids(root: Path) -> list[str]:
    try:
        return list_objects(root, REVIEW_STORE)
    except ObjectStoreError as error:
        raise WebBomIntegrationApplierError(str(error)) from error


def _web_bom_items(root: Path) -> list[dict[str, Any]]:
    bom_dir = root / "stores" / BOM_STORE
    if not bom_dir.exists():
        return []
    items = []
    for path in sorted(bom_dir.glob("*.json")):
        data = _read_json(path)
        object_id = str(data.get("object_id", path.stem)).lower()
        if object_id.startswith("item_web") or "_web_" in object_id or "web_device_001" in object_id:
            items.append(data)
    return items


def _web_conflict_or_unknown_count(root: Path) -> int:
    count = 0
    for relative in ("stores/conflict", "stores/unknown_gap"):
        directory = root / relative
        if not directory.exists():
            continue
        for path in directory.glob("*.json"):
            data = _read_json(path)
            text = json.dumps(data, sort_keys=True).lower()
            if "web_device_001" in path.stem.lower() or "web_device_001" in text:
                count += 1
    return count


def _has_direct_evidence_support(value: Any) -> bool:
    if isinstance(value, Mapping):
        for field in DIRECT_SUPPORT_FIELDS:
            if field in value and _has_non_empty(value.get(field)):
                return True
        return any(_has_direct_evidence_support(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_direct_evidence_support(child) for child in value)
    return False


def _contains_candidate_id(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(_contains_candidate_id(child) for child in value.values())
    if isinstance(value, list):
        return any(_contains_candidate_id(child) for child in value)
    text = str(value)
    return "web_evidence_candidate_" in text or "web_claim_candidate_" in text


def _maps_process_claim_into_item(item: Mapping[str, Any]) -> bool:
    if PROCESS_CLAIM_ID in _as_list(item.get("supporting_claims")):
        return True
    for key, value in item.items():
        lowered = str(key).lower()
        if "process" in lowered and _has_non_empty(value):
            return True
    return False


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


def _material_status(item: Mapping[str, Any]) -> str:
    group = item.get("material_field_group")
    return str(group.get("material_status", "")) if isinstance(group, Mapping) else ""


def _material_value_known(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip()) and value.strip().lower() not in {"unknown", "not known", "not found"}
    if isinstance(value, Mapping):
        if str(value.get("status", "")).strip().lower() == "unknown":
            return False
        if value.get("unknown") is True:
            return False
        return any(_material_value_known(child) for child in value.values())
    return bool(value)


def _normalize_ids(values: Sequence[str] | str | None) -> list[str]:
    if values is None:
        return []
    if isinstance(values, str):
        values = [values]
    return [str(value) for value in values if str(value).strip()]


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _has_non_empty(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, Mapping):
        return bool(value)
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return bool(value)
    return True


def _validation_report(violations: Sequence[Mapping[str, Any]], warnings: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"passed": not violations, "violations": list(violations), "warnings": list(warnings)}


def _violation(field: str, message: str, object_id: str = "") -> dict[str, Any]:
    return {"field": field, "message": message, "object_id": object_id, "blocking": True}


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


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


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


def _validate_object_id(value: str, field: str) -> None:
    if not _has_text(value):
        raise WebBomIntegrationApplierError(f"{field} is required")
    if value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise WebBomIntegrationApplierError(f"{field} must be a safe object id")


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web BOM Integration Application Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: controlled reviewed web BOM integration application",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- bom_integration_decision_count: {report['bom_integration_decision_count']}",
        f"- bom_integration_application_count: {report['bom_integration_application_count']}",
        f"- created_web_bom_item_count: {report['created_web_bom_item_count']}",
        f"- integrated_claim_count: {report['integrated_claim_count']}",
        f"- material_claim_applied_count: {report['material_claim_applied_count']}",
        f"- process_claim_excluded_count: {report['process_claim_excluded_count']}",
        f"- direct_evidence_to_bom_violation_count: {report['direct_evidence_to_bom_violation_count']}",
        f"- process_boundary_violation_count: {report['process_boundary_violation_count']}",
        f"- source_of_truth_violation_count: {report['source_of_truth_violation_count']}",
        f"- unknown_gap_created_count: {report['unknown_gap_created_count']}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Created Web BOM Items",
    ]
    lines.extend(f"- {item}" for item in report["created_web_bom_items"] or ["None"])
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {item['rule']}: {item['message']} ({item.get('object_id', '')})" for item in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Apply controlled web BOM integration decision.")
    subparsers = parser.add_subparsers(dest="command", required=False)

    build_parser = subparsers.add_parser("build-decision")
    build_parser.add_argument("--root", default=".")
    build_parser.add_argument("--decision-id", default=DECISION_ID)
    build_parser.add_argument("--reviewer", default="operator")
    build_parser.add_argument("--rationale", default=None)

    apply_parser = subparsers.add_parser("apply-decision")
    apply_parser.add_argument("--root", default=".")
    apply_parser.add_argument("--decision-id", default=DECISION_ID)

    check_parser = subparsers.add_parser("application-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    command = args.command or "application-check"
    try:
        if command == "build-decision":
            decision = build_web_bom_integration_decision(args.root, decision_id=args.decision_id, reviewer=args.reviewer, rationale=args.rationale)
            result = write_web_bom_integration_decision(args.root, decision)
        elif command == "apply-decision":
            result = apply_web_bom_integration_decision(args.root, args.decision_id)
        elif command == "application-check":
            result = run_web_bom_integration_application_check(args.root)
        else:  # pragma: no cover
            parser.error("unsupported command")
    except WebBomIntegrationApplierError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not isinstance(result, Mapping) or result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

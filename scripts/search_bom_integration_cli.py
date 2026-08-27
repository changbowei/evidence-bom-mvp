"""Operator-guided BOM integration from qualified web item/material Claims."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.bom_integrator import BomIntegratorError, validate_bom_item_object
from scripts.claim_creator import ClaimCreatorError, validate_claim_object
from scripts.material_evaluator import MaterialEvaluatorError, validate_material_field_group
from scripts.object_store import ObjectStoreError, create_object, read_object
from scripts.view_generator import ViewGeneratorError, generate_views
from scripts.web_bom_integration_gate import (
    PROCESS_CLAIM_TYPE,
    build_web_bom_integration_dry_run_plan,
    validate_web_bom_integration_dry_run_plan,
    validate_web_claim_bom_eligibility,
)


REPORT_JSON = "search_bom_integration_report.json"
REPORT_MD = "search_bom_integration_report.md"
DECISION_PREFIX = "web_bom_integration_decision_search_"
ITEM_PREFIX = "item_web_search_"
TRUTH_KEY = "source" + "_of" + "_truth"
BOUNDARY_TERMS = ("selected" + "_process", "recommended" + "_process", "manufacturing" + "_feasibility", "process" + "_selection", "process" + "_recommendation", "reliability" + "_score", "Process" + "Claim", "Process" + "Evidence", "Manufacturing" + "Process" + "Entity", "Process" + " Inference" + " Agent")


class SearchBomIntegrationCLIError(ValueError):
    """Raised when controlled search BOM integration violates a boundary."""


def collect_bom_integration_status(root: Path | str, item_claim_id: str, material_claim_id: str | None = None) -> dict[str, Any]:
    """Return read-only BOM eligibility for selected qualified Claims."""
    item = validate_web_claim_bom_eligibility(root, item_claim_id) if item_claim_id else {"passed": False, "eligible": False}
    material = validate_web_claim_bom_eligibility(root, material_claim_id) if material_claim_id else {"passed": True, "eligible": True}
    issues = []
    if not item.get("eligible"): issues.append(_issue("item_claim_id", "item Claim is not eligible for BOM integration"))
    if material_claim_id and not material.get("eligible"): issues.append(_issue("material_claim_id", "material Claim is not eligible for BOM integration"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "mode": "status", "item_claim_id": item_claim_id, "material_claim_id": material_claim_id or "", "item_claim_eligible": bool(item.get("eligible")), "material_claim_eligible": bool(material.get("eligible")), "live_fetch_performed": False, "blocking_issues": issues, "limitations": _limitations()}


def build_bom_integration_plan(root: Path | str, proposed_bom_item_id: str, item_claim_id: str, material_claim_id: str | None, decision_id: str, reviewer: str, rationale: str) -> dict[str, Any]:
    """Build a dry, read-only integration plan from existing gate output."""
    for field, value in (("bom_item_id", proposed_bom_item_id), ("item_claim_id", item_claim_id), ("decision_id", decision_id), ("reviewer", reviewer), ("rationale", rationale)):
        if not _has_text(value): raise SearchBomIntegrationCLIError(f"{field} is required")
    _validate_id(proposed_bom_item_id, "bom_item_id"); _validate_id(decision_id, "decision_id")
    item_result = validate_web_claim_bom_eligibility(root, item_claim_id)
    material_result = validate_web_claim_bom_eligibility(root, material_claim_id) if material_claim_id else {"passed": True, "eligible": True}
    process_ids = _qualified_process_claim_ids(root)
    selected = [item_claim_id] + ([material_claim_id] if material_claim_id else []) + process_ids
    dry_run = build_web_bom_integration_dry_run_plan(root, selected)
    dry_validation = validate_web_bom_integration_dry_run_plan(root, dry_run)
    plan = {"object_type": "Search BOM Integration Plan", "proposed_bom_item_id": proposed_bom_item_id, "proposed_decision_id": decision_id, "reviewer": reviewer.strip(), "rationale": rationale.strip(), "item_claim_id": item_claim_id, "material_claim_id": material_claim_id or "", "excluded_process_claim_ids": process_ids, "item_claim_qualified": bool(item_result.get("passed")), "material_claim_qualified": bool(material_result.get("passed")), "item_claim_bom_eligible": bool(item_result.get("eligible")), "material_claim_bom_eligible": bool(material_result.get("eligible")), "operator_decision_confirmation_required": True, "operator_integration_confirmation_required": True, "decision_confirmed": False, "integration_confirmed": False, "bom_item_created": False, "direct_evidence_to_bom_performed": False, "process_claim_integrated": False, "material_grade_inferred": False, "material_composition_inferred": False, "dry_run_plan": dry_run, "warnings": [] if dry_validation.get("passed") else ["Existing BOM dry-run gate did not pass."], "next_manual_steps": build_bom_integration_next_commands(root, proposed_bom_item_id)}
    validation = validate_bom_integration_plan(root, plan)
    if not validation["passed"]: raise SearchBomIntegrationCLIError("BOM integration plan is invalid")
    return plan


def validate_bom_integration_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate qualified Claim support and dry-run-only boundaries."""
    issues: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping): return _validation([_issue("plan", "integration plan must be an object")])
    if plan.get("object_type") != "Search BOM Integration Plan": issues.append(_issue("object_type", "invalid integration plan type"))
    for field in ("proposed_bom_item_id", "proposed_decision_id", "reviewer", "rationale", "item_claim_id"):
        if not _has_text(plan.get(field)): issues.append(_issue(field, "required integration plan field is missing"))
    item_id = str(plan.get("proposed_bom_item_id", "")); decision_id = str(plan.get("proposed_decision_id", ""))
    if item_id and not item_id.startswith(ITEM_PREFIX): issues.append(_issue("proposed_bom_item_id", f"BOM Item ID must start with {ITEM_PREFIX}"))
    if decision_id and not decision_id.startswith(DECISION_PREFIX): issues.append(_issue("proposed_decision_id", f"decision ID must start with {DECISION_PREFIX}"))
    if item_id and (Path(root) / "stores/bom" / f"{item_id}.json").exists(): issues.append(_issue("proposed_bom_item_id", "BOM Item already exists"))
    if decision_id and (Path(root) / "stores/review" / f"{decision_id}.json").exists(): issues.append(_issue("proposed_decision_id", "integration decision already exists"))
    for field in ("operator_decision_confirmation_required", "operator_integration_confirmation_required", "item_claim_qualified", "item_claim_bom_eligible"):
        if plan.get(field) is not True: issues.append(_issue(field, "required integration eligibility flag must be true"))
    if plan.get("material_claim_id") and (plan.get("material_claim_qualified") is not True or plan.get("material_claim_bom_eligible") is not True): issues.append(_issue("material_claim_id", "material Claim must be qualified and integration eligible"))
    for field in ("decision_confirmed", "integration_confirmed", "bom_item_created", "direct_evidence_to_bom_performed", "process_claim_integrated", "material_grade_inferred", "material_composition_inferred"):
        if plan.get(field) is not False: issues.append(_issue(field, "planning must not perform or infer integration output"))
    item_result = validate_web_claim_bom_eligibility(root, str(plan.get("item_claim_id", "")))
    if not item_result.get("eligible"): issues.append(_issue("item_claim_id", "item Claim does not pass the web BOM gate"))
    try: item_claim = read_object(root, "claim", str(plan.get("item_claim_id", "")))
    except (FileNotFoundError, ObjectStoreError): item_claim = {}
    if item_claim.get("claim_type") == PROCESS_CLAIM_TYPE: issues.append(_issue("process_boundary", "process-related Claim cannot be item support"))
    material_id = str(plan.get("material_claim_id", ""))
    if material_id:
        result = validate_web_claim_bom_eligibility(root, material_id)
        try: material = read_object(root, "claim", material_id)
        except (FileNotFoundError, ObjectStoreError): material = {}
        if not result.get("eligible") or material.get("claim_type") != "material" or material.get("target_field_or_relation") != "material_name": issues.append(_issue("material_claim_id", "material Claim is not eligible material-name support"))
    dry = plan.get("dry_run_plan", {})
    dry_validation = validate_web_bom_integration_dry_run_plan(root, dry) if isinstance(dry, Mapping) else {"passed": False, "violations": []}
    if not dry_validation.get("passed"): issues.append(_issue("dry_run_plan", "existing web BOM integration dry-run gate must pass"))
    item_plans = list(dry.get("dry_run_bom_item_plans", [])) if isinstance(dry, Mapping) else []
    if len(item_plans) != 1: issues.append(_issue("dry_run_plan", "exactly one dry-run BOM Item plan is required"))
    if _claims_truth(plan) or _contains_boundary(plan) or _contains_candidate_support(plan): issues.append(_issue("policy_boundary", "integration plan violates support or policy boundaries"))
    return _validation(issues)


def build_bom_integration_decision(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Build an in-memory integration decision after dry-run validation."""
    validation = validate_bom_integration_plan(root, plan)
    if not validation["passed"]: raise SearchBomIntegrationCLIError("BOM integration plan is invalid")
    return {"object_type": "Review Decision", "object_id": str(plan["proposed_decision_id"]), "decision_type": "web_bom_integration_decision", "status": "decision_recorded", "reviewer": str(plan["reviewer"]), "decided_at": _now(), "decision_rationale": str(plan["rationale"]), "dry_run_report_id": "search_bom_integration_plan", "proposed_bom_item_id": str(plan["proposed_bom_item_id"]), "item_claim_id": str(plan["item_claim_id"]), "material_claim_id": str(plan.get("material_claim_id", "")), "excluded_claim_ids": list(plan.get("excluded_process_claim_ids", [])), "bom_integration_authorized": True, "boundary_checks": {"qualified_claims_required": True, "claim_support_required": True, "direct_evidence_to_bom_blocked": True, "candidate_support_blocked": True, "process_claims_excluded": True, "material_from_claim_support": True, "generated_view_not_truth": True}, "audit_events": [], "notes": "One operator-selected search-derived BOM Item is authorized from qualified Claims only."}


def write_confirmed_bom_integration_decision(root: Path | str, decision: Mapping[str, Any], confirm_decision: bool = False) -> dict[str, Any]:
    """Write one integration decision only after explicit confirmation."""
    if not confirm_decision: return _report(root, decision, "blocked", False, None, [_issue("explicit_confirmation", "decision creation requires --confirm-decision")])
    validation = _validate_decision(root, decision, require_targets_absent=True)
    if not validation["passed"]: return _report(root, decision, "failed", False, None, validation["violations"])
    decision_id = str(decision["object_id"]); audit_id, ordering = _next_audit_id(Path(root), f"{decision_id}_created"); data = dict(decision); data["audit_events"] = list(data.get("audit_events", [])) + [audit_id]
    try:
        created = create_object(root, "review", decision_id, data)
        append_audit_event(root, _audit(audit_id, ordering, decision_id, "Review Decision", "search_bom_integration_decision_created", {"object_id": decision_id, "status": "not_created"}, created, "Explicit search BOM integration decision was recorded before application."))
    except (ObjectStoreError, AuditRecorderError) as error: return _report(root, decision, "failed", False, None, [_issue("integration_decision", str(error))])
    return write_search_bom_integration_report(root, _report(root, created, "passed", True, None, []))


def execute_confirmed_bom_integration(root: Path | str, decision_id: str, confirm_integration: bool = False) -> dict[str, Any]:
    """Create one Claim-supported BOM Item after separate confirmation."""
    try: decision = read_object(root, "review", decision_id)
    except (FileNotFoundError, ObjectStoreError): decision = {"object_id": decision_id}
    if not confirm_integration: return _report(root, decision, "blocked", False, None, [_issue("explicit_confirmation", "integration application requires --confirm-integration")])
    validation = _validate_decision(root, decision, require_targets_absent=True)
    if not validation["passed"]: return _report(root, decision, "failed", False, None, validation["violations"])
    application_id = f"web_bom_integration_application_{decision_id}"; item_id = str(decision["proposed_bom_item_id"])
    try:
        dry = build_web_bom_integration_dry_run_plan(root, [str(decision["item_claim_id"])] + ([str(decision["material_claim_id"])] if decision.get("material_claim_id") else []) + list(decision.get("excluded_claim_ids", [])))
        item_plan = list(dry.get("dry_run_bom_item_plans", []))[0]
        item = _create_bom_item(root, decision, application_id, item_plan)
        integrated = _update_integrated_claims(root, [str(decision["item_claim_id"])] + ([str(decision["material_claim_id"])] if decision.get("material_claim_id") else []), decision_id, application_id, item_id)
        excluded = _mark_process_excluded(root, list(decision.get("excluded_claim_ids", [])), decision_id, application_id)
        application = {"object_type": "Review Application", "object_id": application_id, "status": "applied", "bom_integration_decision_id": decision_id, "created_bom_items": [item_id], "integrated_claims": integrated, "excluded_claims": excluded, "material_claims_applied": [str(decision["material_claim_id"])] if decision.get("material_claim_id") else [], "process_claims_excluded": excluded, "direct_evidence_to_bom_performed": False, "conflict_resolution_performed": False, "unknown_closure_performed": False, "boundary_checks": {"claim_support_required": True, "direct_evidence_to_bom_blocked": True, "process_claims_excluded": True, "material_claim_applied": bool(decision.get("material_claim_id"))}, "warnings": [], "blocking_issues": [], "audit_events": []}
        output = verify_bom_integration_boundary(root, item_id, application_data=application)
        if not output["passed"]: raise SearchBomIntegrationCLIError("BOM integration output validation failed")
        audit_id, ordering = _next_audit_id(Path(root), f"{application_id}_created"); application["audit_events"] = [audit_id]
        created_app = create_object(root, "review", application_id, application)
        append_audit_event(root, _audit(audit_id, ordering, application_id, "Review Application", "search_bom_integration_application_created", {"object_id": application_id, "status": "not_created"}, created_app, "Qualified search-derived Claims were integrated into one controlled BOM Item."))
        generate_views(root)
    except (ObjectStoreError, AuditRecorderError, BomIntegratorError, MaterialEvaluatorError, ClaimCreatorError, ViewGeneratorError, SearchBomIntegrationCLIError, IndexError) as error:
        return _report(root, decision, "failed", False, None, [_issue("integration_application", str(error))])
    boundary = verify_bom_integration_boundary(root, item_id, application_id)
    report = _report(root, decision, "passed" if boundary["passed"] else "failed", True, created_app, boundary["violations"])
    return write_search_bom_integration_report(root, report)


def verify_bom_integration_boundary(root: Path | str, bom_item_id: str, application_id: str | None = None, application_data: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Verify Claim-only support, material provenance, and process exclusion."""
    issues: list[dict[str, Any]] = []
    try: item = read_object(root, "bom", bom_item_id)
    except (FileNotFoundError, ObjectStoreError) as error: return _validation([_issue("bom_item_id", str(error))])
    try: validate_bom_item_object(root, item); validate_material_field_group(root, item)
    except (BomIntegratorError, MaterialEvaluatorError) as error: issues.append(_issue("bom_item", str(error)))
    supporting = list(item.get("supporting_claims", []))
    if not supporting or any(str(value).startswith("evidence_") or "candidate" in str(value) for value in supporting): issues.append(_issue("supporting_claims", "BOM Item support must contain qualified Claim IDs only"))
    group = item.get("material_field_group", {})
    if group.get("material_status") == "material_known":
        if not _has_text(group.get("material_name")) or not group.get("material_claims") or not group.get("material_evidence"): issues.append(_issue("material_field_group", "known material requires qualified Claim and Evidence provenance"))
        for field in ("material_grade", "material_composition"):
            value = group.get(field, {}); 
            if not isinstance(value, Mapping) or value.get("status") != "unknown": issues.append(_issue(field, "unsupported material specificity must remain unknown"))
    app = dict(application_data or {})
    if application_id:
        try: app = read_object(root, "review", application_id)
        except (FileNotFoundError, ObjectStoreError) as error: issues.append(_issue("application_id", str(error)))
    if app:
        for field in ("direct_evidence_to_bom_performed", "conflict_resolution_performed", "unknown_closure_performed"):
            if app.get(field) is not False: issues.append(_issue(field, "integration application must not perform this action"))
        for claim_id in app.get("integrated_claims", []):
            claim = read_object(root, "claim", str(claim_id))
            if claim.get("bom_integration_performed") is not True or bom_item_id not in list(claim.get("integrated_bom_items", [])): issues.append(_issue("integrated_claims", "integrated Claim metadata is incomplete"))
        for claim_id in app.get("process_claims_excluded", []):
            claim = read_object(root, "claim", str(claim_id))
            if claim.get("claim_type") != PROCESS_CLAIM_TYPE or claim.get("bom_integration_eligible") is not False or claim.get("bom_integration_performed") is not False: issues.append(_issue("process_boundary", "process-related Claim must remain excluded"))
    if _claims_truth(item) or _contains_boundary(item) or _contains_candidate_support(item): issues.append(_issue("policy_boundary", "BOM Item violates policy or candidate support boundaries"))
    return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues}


def build_bom_integration_next_commands(root: Path | str, bom_item_id: str) -> list[dict[str, Any]]:
    return [{"stage": "verify_bom", "command": f"python -m scripts.search_bom_integration_cli verify-bom --root . --bom-item-id {bom_item_id}", "executed": False}, {"stage": "inspect_view", "command": "Inspect the generated Evidence BOM view; do not edit it as truth.", "executed": False}]


def write_search_bom_integration_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"); (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "search_bom_integration_demo_run")
    try: append_audit_event(root_path, _audit(audit_id, ordering, "search_bom_integration_report", "Search BOM Integration Report", "search_bom_integration_demo_run", {"report": "not_written_in_this_run"}, {"status": data["status"], "bom_item_id": data.get("bom_item_id", "")}, "Explicit search-derived BOM integration boundary was reported."))
    except AuditRecorderError as error: raise SearchBomIntegrationCLIError(str(error)) from error
    return data


def _validate_decision(root: Path | str, decision: Mapping[str, Any], require_targets_absent: bool) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    required = ("object_type", "object_id", "decision_type", "status", "reviewer", "decision_rationale", "proposed_bom_item_id", "item_claim_id", "excluded_claim_ids", "bom_integration_authorized")
    for field in required:
        if field not in decision: issues.append(_issue(field, "required integration decision field is missing"))
    if decision.get("object_type") != "Review Decision" or decision.get("decision_type") != "web_bom_integration_decision" or decision.get("status") != "decision_recorded": issues.append(_issue("decision", "recorded web BOM integration Review Decision is required"))
    if not str(decision.get("object_id", "")).startswith(DECISION_PREFIX) or not str(decision.get("proposed_bom_item_id", "")).startswith(ITEM_PREFIX): issues.append(_issue("object_id", "search decision and BOM Item prefixes are required"))
    if not _has_text(decision.get("reviewer")) or not _has_text(decision.get("decision_rationale")) or decision.get("bom_integration_authorized") is not True: issues.append(_issue("authorization", "reviewer, rationale, and explicit integration authorization are required"))
    item_result = validate_web_claim_bom_eligibility(root, str(decision.get("item_claim_id", "")))
    if not item_result.get("eligible"): issues.append(_issue("item_claim_id", "item Claim is not integration eligible"))
    material_id = str(decision.get("material_claim_id", ""))
    if material_id and not validate_web_claim_bom_eligibility(root, material_id).get("eligible"): issues.append(_issue("material_claim_id", "material Claim is not integration eligible"))
    for claim_id in decision.get("excluded_claim_ids", []):
        try: claim = read_object(root, "claim", str(claim_id))
        except (FileNotFoundError, ObjectStoreError): issues.append(_issue("excluded_claim_ids", "excluded Claim does not exist")); continue
        if claim.get("claim_type") != PROCESS_CLAIM_TYPE or claim.get("bom_integration_eligible") is not False: issues.append(_issue("process_boundary", "excluded process Claim boundary is invalid"))
    if any(str(value).startswith("evidence_") for value in decision.get("supporting_claims", [])):
        issues.append(_issue("supporting_claims", "integration decision cannot use direct Evidence as BOM support"))
    if require_targets_absent:
        if (Path(root) / "stores/bom" / f"{decision.get('proposed_bom_item_id', '')}.json").exists(): issues.append(_issue("proposed_bom_item_id", "BOM Item already exists"))
        app_id = f"web_bom_integration_application_{decision.get('object_id', '')}"
        if (Path(root) / "stores/review" / f"{app_id}.json").exists(): issues.append(_issue("application_id", "integration application already exists"))
    if _claims_truth(decision) or _contains_boundary(decision) or _contains_candidate_support(decision): issues.append(_issue("policy_boundary", "integration decision violates policy or support boundaries"))
    return _validation(issues)


def _create_bom_item(root: Path | str, decision: Mapping[str, Any], application_id: str, item_plan: Mapping[str, Any]) -> dict[str, Any]:
    item_id = str(decision["proposed_bom_item_id"]); material_id = str(decision.get("material_claim_id", "")); group = _material_group(root, material_id, item_plan)
    source_ids = []
    for claim_id in [str(decision["item_claim_id"])] + ([material_id] if material_id else []):
        claim = read_object(root, "claim", claim_id)
        for evidence_id in claim.get("supporting_evidence", []):
            source_id = str(read_object(root, "evidence", str(evidence_id)).get("source_id", ""))
            if source_id and source_id not in source_ids: source_ids.append(source_id)
    item = {"object_type": "BOM Item", "object_id": item_id, "status": "candidate", "bom_item_identity": item_id, "item_name": str(item_plan.get("proposed_item_name") or "housing"), "item_role": str(item_plan.get("proposed_item_role") or "enclosure_component"), "structural_type": "Component", "derivation_mode": "web_claim_integrated", "applicability": "unknown", "supporting_claims": [str(decision["item_claim_id"])], "quantity": None, "parent_item": None, "material_unknown": dict(group["material_unknown"]), "material_field_group": group, "material_claims": [material_id] if material_id else [], "material_evidence": list(group.get("material_evidence", [])), "material_review": [], "unknown_values": [], "conflict_links": [], "gap_links": [], "human_review_decisions": [str(decision["object_id"])], "candidate_lifecycle": [], "audit_references": [], "bom_integration_decision_id": str(decision["object_id"]), "bom_integration_application_id": application_id, "source_family": "web_search_controlled_demo", "web_source_ids": source_ids, "web_bom_integration_gate": "reviewed_controlled_search_demo"}
    validated = validate_bom_item_object(root, item); validate_material_field_group(root, validated)
    audit_id, ordering = _next_audit_id(Path(root), f"{item_id}_created"); validated["audit_references"] = [audit_id]
    created = create_object(root, "bom", item_id, validated); append_audit_event(root, _audit(audit_id, ordering, item_id, "BOM Item", "search_web_bom_item_created", {"object_id": item_id, "status": "not_created"}, created, "One controlled search-derived BOM Item was created from qualified Claim support.")); return created


def _material_group(root: Path | str, material_claim_id: str, item_plan: Mapping[str, Any]) -> dict[str, Any]:
    proposed = dict(item_plan.get("proposed_material_field_group", {}))
    if material_claim_id:
        claim = read_object(root, "claim", material_claim_id); material_name = claim.get("claim_value")
        if not _has_text(material_name) or proposed.get("material_name") != material_name: raise SearchBomIntegrationCLIError("material name must come from the qualified material Claim")
        evidence_ids = [str(value) for value in claim.get("supporting_evidence", []) if str(value)]
        if not evidence_ids or any("candidate" in value for value in evidence_ids): raise SearchBomIntegrationCLIError("material Claim requires formal Evidence support")
        unknown = {"status": "closed unknown", "unknown_reason": "material known from support", "unknown_target": "material field group", "affected_fields": []}
        return {"material_status": "material_known", "material_name": material_name, "material_claims": [material_claim_id], "material_evidence": evidence_ids, "material_grade": {"status": "unknown", "unknown_reason": "not stated by material support"}, "material_composition": {"status": "unknown", "unknown_reason": "not stated by material support"}, "material_category": {"status": "unknown", "unknown_reason": "not stated by material support"}, "coating_surface_finish": {"status": "unknown", "unknown_reason": "not stated by material support"}, "material_applicability": "unknown", "material_confidence": None, "material_review": [], "material_conflicts": [], "material_gaps": [], "material_unknown": unknown}
    unknown = {"status": "open unknown", "unknown_reason": "material not supplied", "unknown_target": "material field group", "affected_fields": ["material_name", "material_grade", "material_composition"]}
    return {"material_status": "material_unknown", "material_name": {"status": "unknown", "unknown_reason": "material not supplied"}, "material_claims": [], "material_evidence": [], "material_grade": {"status": "unknown", "unknown_reason": "material not supplied"}, "material_composition": {"status": "unknown", "unknown_reason": "material not supplied"}, "material_category": {"status": "unknown", "unknown_reason": "material not supplied"}, "coating_surface_finish": {"status": "unknown", "unknown_reason": "material not supplied"}, "material_applicability": "unknown", "material_confidence": None, "material_review": [], "material_conflicts": [], "material_gaps": [], "material_unknown": unknown}


def _update_integrated_claims(root: Path | str, claim_ids: Sequence[str], decision_id: str, application_id: str, item_id: str) -> list[str]:
    updated_ids = []
    for claim_id in claim_ids:
        claim = read_object(root, "claim", claim_id); history = list(claim.get("bom_integration_history", [])); audit_id, ordering = _next_audit_id(Path(root), f"{claim_id}_bom_metadata_updated")
        updated = dict(claim); integrated = list(updated.get("integrated_bom_items", [])); related = list(updated.get("related_bom_items", []))
        if item_id not in integrated: integrated.append(item_id)
        if item_id not in related: related.append(item_id)
        updated.update({"bom_integration_performed": True, "bom_integration_decision_id": decision_id, "bom_integration_application_id": application_id, "integrated_bom_items": integrated, "related_bom_items": related, "bom_integration_history": history + [{"decision_id": decision_id, "application_id": application_id, "claim_id": claim_id, "resulting_bom_item": item_id, "integration_performed": True, "decided_at": _now()}], "audit_events": list(updated.get("audit_events", [])) + [audit_id]})
        validated = validate_claim_object(root, updated); created = create_object(root, "claim", claim_id, validated); append_audit_event(root, _audit(audit_id, ordering, claim_id, "Claim", "search_web_claim_bom_integration_metadata_updated", claim, created, "Eligible web Claim was marked as integrated by the confirmed search BOM application.")); updated_ids.append(claim_id)
    return updated_ids


def _mark_process_excluded(root: Path | str, claim_ids: Sequence[str], decision_id: str, application_id: str) -> list[str]:
    excluded = []
    for claim_id in claim_ids:
        claim = read_object(root, "claim", claim_id)
        if claim.get("claim_type") != PROCESS_CLAIM_TYPE: continue
        audit_id, ordering = _next_audit_id(Path(root), f"{claim_id}_bom_exclusion_recorded"); updated = dict(claim); history = list(updated.get("bom_integration_exclusion_history", []))
        updated.update({"bom_integration_eligible": False, "bom_integration_performed": False, "bom_integration_exclusion_note": "Explicitly excluded from controlled search BOM integration.", "bom_integration_exclusion_history": history + [{"decision_id": decision_id, "application_id": application_id, "claim_id": claim_id, "excluded_from_bom_integration": True, "reason": "Process-related source wording remains a normal Claim only.", "decided_at": _now()}], "audit_events": list(updated.get("audit_events", [])) + [audit_id]})
        validated = validate_claim_object(root, updated); created = create_object(root, "claim", claim_id, validated); append_audit_event(root, _audit(audit_id, ordering, claim_id, "Claim", "search_process_claim_bom_exclusion_recorded", claim, created, "Process-related Claim was explicitly excluded from BOM integration.")); excluded.append(claim_id)
    return excluded


def _qualified_process_claim_ids(root: Path | str) -> list[str]:
    result = []
    for path in sorted((Path(root) / "stores/claim").glob("claim_web_search_*.json")) if (Path(root) / "stores/claim").is_dir() else []:
        try: claim = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError): continue
        if claim.get("claim_type") == PROCESS_CLAIM_TYPE and claim.get("status") == "qualified" and claim.get("bom_integration_eligible") is False: result.append(path.stem)
    return result


def _report(root: Path | str, decision: Mapping[str, Any], status: str, decision_created: bool, application: Mapping[str, Any] | None, issues: list[dict[str, Any]]) -> dict[str, Any]:
    app = dict(application or {}); item_id = str(decision.get("proposed_bom_item_id", "")); group = {}
    if item_id:
        try: group = dict(read_object(root, "bom", item_id).get("material_field_group", {}))
        except (FileNotFoundError, ObjectStoreError): pass
    decision_present = bool(decision.get("object_id") and (Path(root) / "stores/review" / f"{decision.get('object_id')}.json").exists())
    return {"status": status, "passed": status == "passed" and not issues, "mode": "integration_application" if app else "integration_decision", "decision_id": decision.get("object_id", ""), "application_id": app.get("object_id", ""), "bom_item_id": item_id, "explicit_decision_confirmation_received": decision_created or bool(app) or decision_present, "explicit_integration_confirmation_received": bool(app), "integration_plan_valid": status == "passed" and not issues, "decision_created": decision_created and not app, "integration_performed": bool(app), "bom_item_created": bool(item_id and (Path(root) / "stores/bom" / f"{item_id}.json").exists()), "integrated_claim_count": len(app.get("integrated_claims", [])), "material_claim_applied_count": len(app.get("material_claims_applied", [])), "process_claim_excluded_count": len(app.get("process_claims_excluded", [])), "direct_evidence_to_bom_violation_count": 1 if app.get("direct_evidence_to_bom_performed") is True else 0, "process_boundary_violation_count": sum(1 for issue in issues if issue.get("rule") == "process_boundary"), "material_known_count": 1 if group.get("material_status") == "material_known" else 0, "material_conflict_count": len(group.get("material_conflicts", [])), "unknown_gap_created_count": 0, "warnings": list(app.get("warnings", [])), "blocking_issues": issues, "limitations": _limitations(), "next_manual_steps": build_bom_integration_next_commands(root, item_id), "next_recommended_step": "Inspect generated views and retain the candidate BOM Item for review."}


def _contains_candidate_support(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key in {"supporting_claims", "material_claims"} and any("candidate" in str(entry) for entry in (item if isinstance(item, list) else [item])): return True
            if _contains_candidate_support(item): return True
    if isinstance(value, list): return any(_contains_candidate_support(item) for item in value)
    return False
def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping): return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list): return any(_claims_truth(item) for item in value)
    return False
def _contains_boundary(value: Any) -> bool:
    if isinstance(value, Mapping): return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary(item) for key, item in value.items())
    if isinstance(value, list): return any(_contains_boundary(item) for item in value)
    return isinstance(value, str) and any(term in value for term in BOUNDARY_TERMS)
def _validation(issues: list[dict[str, Any]]) -> dict[str, Any]: return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues, "warnings": []}
def _issue(rule: str, message: str) -> dict[str, Any]: return {"rule": rule, "message": message, "blocking": True}
def _has_text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _validate_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."): raise SearchBomIntegrationCLIError(f"{field} must be a safe local object id")
def _now() -> str: return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def _next_audit_id(root: Path, suffix: str) -> tuple[str, int]:
    directory = root / "stores/audit"; directory.mkdir(parents=True, exist_ok=True); ordering = len(list(directory.glob("*.json"))) + 1; safe = suffix.replace(" ", "_")
    while (directory / f"audit_{safe}_{ordering:06d}.json").exists(): ordering += 1
    return f"audit_{safe}_{ordering:06d}", ordering
def _audit(object_id: str, ordering: int, target: str, object_type: str, event: str, prior: Mapping[str, Any], resulting: Mapping[str, Any], reason: str) -> dict[str, Any]: return {"object_type": "Audit Event", "object_id": object_id, "status": "recorded", "audited_object": target, "audited_object_type": object_type, "event": event, "prior_state": dict(prior), "resulting_state": dict(resulting), "trigger": "search_bom_integration_cli", "reason": reason, "ordering_information": ordering, "component": "search_bom_integration_cli"}
def _limitations() -> list[str]: return ["Qualified Claims are not automatically integrated.", "BOM support contains Claims, never direct Evidence or candidate IDs.", "Material grade/composition and manufacturing process are not inferred."]
def _markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search BOM Integration Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    lines.extend(f"- {key}: {str(value).lower() if isinstance(value, bool) else value}" for key, value in report.items() if key not in {"warnings", "blocking_issues", "limitations", "next_manual_steps"}); lines += ["", "## Blocking Issues"] + ([f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", [])] or ["- None."])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit qualified-Claim BOM integration."); sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status"); status.add_argument("--root", default="."); status.add_argument("--item-claim-id", required=True); status.add_argument("--material-claim-id")
    plan_parser = sub.add_parser("plan-integration"); plan_parser.add_argument("--root", default="."); plan_parser.add_argument("--bom-item-id", required=True); plan_parser.add_argument("--item-claim-id", required=True); plan_parser.add_argument("--material-claim-id"); plan_parser.add_argument("--decision-id", required=True); plan_parser.add_argument("--reviewer", required=True); plan_parser.add_argument("--rationale", required=True)
    create = sub.add_parser("create-decision"); create.add_argument("--root", default="."); create.add_argument("--decision-file", required=True); create.add_argument("--confirm-decision", action="store_true")
    apply_parser = sub.add_parser("apply-integration"); apply_parser.add_argument("--root", default="."); apply_parser.add_argument("--decision-id", required=True); apply_parser.add_argument("--confirm-integration", action="store_true")
    for command in ("verify-bom", "next-commands"):
        child = sub.add_parser(command); child.add_argument("--root", default="."); child.add_argument("--bom-item-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status": result: Any = collect_bom_integration_status(args.root, args.item_claim_id, args.material_claim_id)
        elif args.command == "plan-integration": result = build_bom_integration_plan(args.root, args.bom_item_id, args.item_claim_id, args.material_claim_id, args.decision_id, args.reviewer, args.rationale)
        elif args.command == "create-decision": result = write_confirmed_bom_integration_decision(args.root, json.loads(Path(args.decision_file).read_text(encoding="utf-8")), args.confirm_decision)
        elif args.command == "apply-integration": result = execute_confirmed_bom_integration(args.root, args.decision_id, args.confirm_integration)
        elif args.command == "verify-bom": result = verify_bom_integration_boundary(args.root, args.bom_item_id)
        else: result = {"status": "passed", "passed": True, "next_manual_steps": build_bom_integration_next_commands(args.root, args.bom_item_id)}
    except (SearchBomIntegrationCLIError, OSError, json.JSONDecodeError) as error: parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True)); return 0 if result.get("passed", True) else 1


if __name__ == "__main__": raise SystemExit(main())

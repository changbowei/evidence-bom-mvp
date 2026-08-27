"""Dry-run gate for future web-derived BOM integration."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.claim_creator import ClaimCreatorError, validate_claim_object
from scripts.evidence_creator import EvidenceCreatorError, validate_evidence_object
from scripts.object_store import ObjectStoreError, list_objects, read_object
from scripts.web_claim_candidate_generator import PROCESS_CLAIM_TYPE, PROCESS_FIELD


CLAIM_STORE = "claim"
EVIDENCE_STORE = "evidence"
SOURCE_STORE = "source"
REPORT_JSON = "web_bom_integration_gate_report.json"
REPORT_MD = "web_bom_integration_gate_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
QUALIFICATION_GATE_VALUE = "passed"
CONTROLLED_WEB_BOM_ITEM_ID = "item_web_device_001_housing"
CONTROLLED_WEB_BOM_DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
CONTROLLED_WEB_BOM_APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
CONTROLLED_ITEM_CLAIM_ID = "claim_web_device_001_housing_exists"
CONTROLLED_MATERIAL_CLAIM_ID = "claim_web_device_001_housing_material_abs"
CONTROLLED_MATERIAL_EVIDENCE_ID = "evidence_web_device_001_housing_material_abs"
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


class WebBomIntegrationGateError(ValueError):
    """Raised when Step 39A dry-run boundaries are violated."""


def load_qualified_web_claims(root: Path | str) -> list[dict[str, Any]]:
    """Load qualified web-derived Claims in stable order."""
    root_path = Path(root)
    claims = []
    for claim_id in _list_claim_ids(root_path):
        try:
            claim = read_object(root_path, CLAIM_STORE, claim_id)
        except (FileNotFoundError, ObjectStoreError):
            continue
        if _is_web_claim(claim) and claim.get("status") == "qualified":
            claims.append(claim)
    return sorted(claims, key=lambda item: str(item.get("object_id", "")))


def load_supporting_web_evidence(root: Path | str, claim: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Load supporting converted web Evidence objects for a Claim."""
    evidence_objects = []
    for evidence_id in _as_list(claim.get("supporting_evidence")):
        evidence_id_text = str(evidence_id)
        if "candidate" in evidence_id_text:
            raise WebBomIntegrationGateError("Claim support must use Evidence objects, not candidate ids")
        try:
            evidence = read_object(root, EVIDENCE_STORE, evidence_id_text)
            validate_evidence_object(evidence, root=root)
        except (FileNotFoundError, ObjectStoreError, EvidenceCreatorError) as error:
            raise WebBomIntegrationGateError("supporting web Evidence object is missing or invalid") from error
        evidence_objects.append(evidence)
    return evidence_objects


def validate_web_claim_bom_eligibility(root: Path | str, claim_id: str) -> dict[str, Any]:
    """Validate whether a qualified web Claim can enter a future integration dry-run."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        claim = read_object(root_path, CLAIM_STORE, claim_id)
        validate_claim_object(root_path, claim)
    except (FileNotFoundError, ObjectStoreError, ClaimCreatorError) as error:
        return _eligibility_report(False, False, "invalid_claim", [_violation("claim_id", str(error), claim_id)], warnings)

    process_restricted = claim.get("claim_type") == PROCESS_CLAIM_TYPE
    if not _is_web_claim(claim):
        violations.append(_violation("claim_id", "Claim must be a web-derived Claim", claim_id))
    if claim.get("status") != "qualified":
        violations.append(_violation("status", "Claim must be qualified", claim_id))
    if claim.get("qualification_status") != "qualified":
        violations.append(_violation("qualification_status", "Claim qualification status must be qualified", claim_id))
    if not _has_text(claim.get("qualification_decision_id")):
        violations.append(_violation("qualification_decision_id", "Claim must reference qualification decision", claim_id))
    if claim.get("web_claim_qualification_gate") != QUALIFICATION_GATE_VALUE:
        violations.append(_violation("qualification_gate", "Claim must pass web Claim qualification gate", claim_id))
    if claim.get("bom_integration_performed") is not False and not _is_allowed_controlled_integrated_claim(claim):
        violations.append(_violation("bom_boundary", "Claim must not have BOM integration performed outside the controlled application", claim_id))
    if claim.get("bom_integration_decision_required") is not True:
        violations.append(_violation("bom_boundary", "Claim must require a later BOM integration decision", claim_id))
    if process_restricted:
        if claim.get("bom_integration_eligible") is not False:
            violations.append(_violation("process_boundary", "process-related Claim must be excluded from BOM integration", claim_id))
        if claim.get("target_field_or_relation") != PROCESS_FIELD:
            violations.append(_violation("process_boundary", "process-related Claim must keep safe target field", claim_id))
        if "process_boundary" not in _as_list(claim.get("risk_flags")):
            violations.append(_violation("process_boundary", "process-related Claim must keep process boundary flag", claim_id))
    elif claim.get("bom_integration_eligible") is not True:
        violations.append(_violation("bom_boundary", "Claim must be marked future BOM eligible", claim_id))
    if not _has_non_empty(claim.get("supporting_evidence")):
        violations.append(_violation("supporting_evidence", "Claim requires supporting Evidence", claim_id))
    if _claims_truth_authority(claim):
        violations.append(_violation("truth_authority", "Claim must not claim truth authority", claim_id))
    if _contains_boundary_term(claim):
        violations.append(_violation("policy_boundary", "Claim contains a disallowed boundary marker", claim_id))
    if _claims_final_or_direct_bom(claim):
        violations.append(_violation("bom_boundary", "Claim must not claim final BOM activity", claim_id))

    evidence_objects: list[dict[str, Any]] = []
    if _has_non_empty(claim.get("supporting_evidence")):
        try:
            evidence_objects = load_supporting_web_evidence(root_path, claim)
        except WebBomIntegrationGateError as error:
            violations.append(_violation("supporting_evidence", str(error), claim_id))
    for evidence in evidence_objects:
        _append_evidence_violations(root_path, evidence, claim_id, violations)

    if violations:
        return _eligibility_report(False, False, "invalid", violations, warnings)
    if process_restricted:
        return _eligibility_report(True, False, "process boundary restricted", violations, warnings)
    return _eligibility_report(True, True, "eligible for future dry-run integration", violations, warnings)


def group_web_claims_for_bom_dry_run(root: Path | str, claim_ids: Sequence[str] | None = None) -> dict[str, Any]:
    """Group qualified web Claims into future BOM dry-run buckets."""
    root_path = Path(root)
    selected_ids = set(_normalize_ids(claim_ids)) if claim_ids else None
    eligible_claims = []
    excluded_claims = []
    invalid_claims = []
    for claim in load_qualified_web_claims(root_path):
        claim_id = str(claim.get("object_id", ""))
        if selected_ids is not None and claim_id not in selected_ids:
            continue
        result = validate_web_claim_bom_eligibility(root_path, claim_id)
        entry = {
            "claim_id": claim_id,
            "claim_type": claim.get("claim_type", ""),
            "target_object": claim.get("target_object", ""),
            "eligible": bool(result.get("eligible")),
            "reason": result.get("reason", ""),
        }
        if result.get("eligible"):
            eligible_claims.append(claim)
        elif result.get("passed") and claim.get("claim_type") == PROCESS_CLAIM_TYPE:
            excluded_claims.append(dict(entry, boundary_preserved=True))
        else:
            invalid_claims.append(dict(entry, violations=result.get("violations", [])))
    return {
        "eligible_claims": eligible_claims,
        "excluded_claims": excluded_claims,
        "invalid_claims": invalid_claims,
    }


def build_web_bom_integration_dry_run_plan(root: Path | str, claim_ids: Sequence[str] | None = None) -> dict[str, Any]:
    """Build a dry-run plan without writing BOM objects or mutating Claims."""
    root_path = Path(root)
    grouped = group_web_claims_for_bom_dry_run(root_path, claim_ids)
    eligible_claims = grouped["eligible_claims"]
    by_target: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for claim in eligible_claims:
        target = _target_key(claim)
        bucket = by_target.setdefault(target, {"item": [], "material": [], "other": []})
        claim_type = str(claim.get("claim_type", ""))
        field = str(claim.get("target_field_or_relation", ""))
        if claim_type == "item_existence" or field == "item_existence":
            bucket["item"].append(claim)
        elif claim_type == "material" or field == "material_name":
            bucket["material"].append(claim)
        else:
            bucket["other"].append(claim)

    dry_run_plans = []
    material_conflicts = []
    for target, bucket in sorted(by_target.items()):
        item_claims = bucket["item"]
        material_claims = bucket["material"]
        if not item_claims:
            continue
        material_values = sorted({str(claim.get("claim_value", "")).strip() for claim in material_claims if _has_text(claim.get("claim_value"))})
        if len(material_values) > 1:
            material_conflicts.append({"target_object": target, "conflicting_values": material_values, "claim_ids": [str(c["object_id"]) for c in material_claims]})
            material_group = _unknown_material_group("material conflict requires future Conflict handling")
        elif len(material_values) == 1:
            material_group = _known_material_group(root_path, material_values[0], material_claims)
        else:
            material_group = _unknown_material_group("material not stated by eligible web material Claim")
        dry_run_plans.append(
            {
                "dry_run_only": True,
                "bom_item_created": False,
                "bom_integration_performed": False,
                "proposed_bom_item_id": _proposed_bom_id(target, item_claims[0]),
                "proposed_item_name": target,
                "proposed_item_role": _proposed_item_role(target),
                "proposed_supporting_claims": [str(claim["object_id"]) for claim in item_claims],
                "proposed_material_field_group": material_group,
                "excluded_claims": [entry["claim_id"] for entry in grouped["excluded_claims"]],
                "notes": "Dry-run only; no BOM Item is written.",
            }
        )

    plan = {
        "object_type": "Web BOM Integration Dry-run Plan",
        "status": "dry_run_only",
        "dry_run_only": True,
        "bom_item_created": False,
        "bom_integration_performed": False,
        "claim_bom_integration_performed": False,
        "qualified_web_claims": [str(claim["object_id"]) for claim in load_qualified_web_claims(root_path) if claim_ids is None or str(claim["object_id"]) in set(_normalize_ids(claim_ids))],
        "eligible_claims": [str(claim["object_id"]) for claim in eligible_claims],
        "excluded_claims": grouped["excluded_claims"],
        "invalid_claims": grouped["invalid_claims"],
        "dry_run_bom_item_plans": dry_run_plans,
        "material_conflicts": material_conflicts,
        "actual_web_bom_object_count": _web_bom_object_count(root_path),
        "limitations": [
            "Dry-run eligibility is not BOM integration.",
            "No BOM Item is created or updated by Step 39A.",
            "Actual web-derived BOM integration remains deferred.",
        ],
    }
    return plan


def validate_web_bom_integration_dry_run_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate that a dry-run plan stays dry-run-only and boundary safe."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation_report([_violation("plan", "dry-run plan must be an object")], warnings)
    if plan.get("dry_run_only") is not True:
        violations.append(_violation("dry_run_only", "plan must be dry-run only"))
    for field in ("bom_item_created", "bom_integration_performed", "claim_bom_integration_performed"):
        if plan.get(field) is not False:
            violations.append(_violation(field, "dry-run plan must not perform this action"))
    if _claims_truth_authority(plan):
        violations.append(_violation("truth_authority", "dry-run plan must not claim truth authority"))
    if _contains_boundary_term(plan):
        violations.append(_violation("policy_boundary", "dry-run plan contains a disallowed boundary marker"))
    if _contains_candidate_support(plan):
        violations.append(_violation("candidate_boundary", "dry-run plan must not use Evidence Candidate ids as BOM support"))
    if _disallowed_web_bom_object_count(root_path):
        violations.append(_violation("bom_boundary", "unreviewed or invalid web-derived BOM object exists"))

    for index, item_plan in enumerate(_as_list(plan.get("dry_run_bom_item_plans"))):
        if not isinstance(item_plan, Mapping):
            violations.append(_violation(f"dry_run_bom_item_plans[{index}]", "dry-run item plan must be an object"))
            continue
        for field in ("bom_item_created", "bom_integration_performed"):
            if item_plan.get(field) is not False:
                violations.append(_violation(f"dry_run_bom_item_plans[{index}].{field}", "item plan must remain dry-run only"))
        if _has_direct_evidence_support(item_plan):
            violations.append(_violation(f"dry_run_bom_item_plans[{index}]", "BOM plan must not link directly to Evidence"))
        if _maps_process_claim_to_bom_field(item_plan):
            violations.append(_violation(f"dry_run_bom_item_plans[{index}]", "process-related Claim must not map into BOM process fields"))
        for claim_id in _as_list(item_plan.get("proposed_supporting_claims")):
            result = validate_web_claim_bom_eligibility(root_path, str(claim_id))
            if not result.get("eligible"):
                violations.append(_violation(f"dry_run_bom_item_plans[{index}].proposed_supporting_claims", "supporting Claim is not eligible", str(claim_id)))
        material_group = item_plan.get("proposed_material_field_group")
        if isinstance(material_group, Mapping):
            for claim_id in _as_list(material_group.get("material_claims")):
                result = validate_web_claim_bom_eligibility(root_path, str(claim_id))
                if not result.get("eligible"):
                    violations.append(_violation(f"dry_run_bom_item_plans[{index}].material_claims", "material Claim is not eligible", str(claim_id)))
        else:
            violations.append(_violation(f"dry_run_bom_item_plans[{index}].material", "material field group is required"))

    for excluded in _as_list(plan.get("excluded_claims")):
        if isinstance(excluded, Mapping):
            claim_id = str(excluded.get("claim_id", ""))
            try:
                claim = read_object(root_path, CLAIM_STORE, claim_id)
            except (FileNotFoundError, ObjectStoreError):
                violations.append(_violation("excluded_claims", "excluded Claim does not exist", claim_id))
                continue
            if claim.get("claim_type") == PROCESS_CLAIM_TYPE and excluded.get("boundary_preserved") is not True:
                violations.append(_violation("excluded_claims", "process Claim exclusion must preserve boundary", claim_id))
    return _validation_report(_sanitize_issues(violations), _sanitize_issues(warnings))


def run_web_bom_integration_gate_check(root: Path | str) -> dict[str, Any]:
    """Run the Step 39A dry-run gate and write reports."""
    root_path = Path(root)
    claims = load_qualified_web_claims(root_path)
    qualified_count = len(claims)
    eligibility_results = {str(claim["object_id"]): validate_web_claim_bom_eligibility(root_path, str(claim["object_id"])) for claim in claims}
    eligible_count = sum(1 for result in eligibility_results.values() if result.get("eligible"))
    process_restricted_count = sum(1 for claim in claims if claim.get("claim_type") == PROCESS_CLAIM_TYPE and claim.get("bom_integration_eligible") is False)
    plan = build_web_bom_integration_dry_run_plan(root_path)
    plan_validation = validate_web_bom_integration_dry_run_plan(root_path, plan)
    actual_bom_count = _web_bom_object_count(root_path)
    bom_activity_count = _bom_activity_count(root_path)
    claim_activity_count = sum(1 for claim in claims if claim.get("bom_integration_performed") is True)
    direct_count = _direct_evidence_violation_count(plan)
    violations = []
    for claim_id, result in eligibility_results.items():
        if not result.get("passed"):
            violations.extend(dict(item, object_id=claim_id) for item in result.get("violations", []))
    violations.extend(plan_validation.get("violations", []))
    if _disallowed_web_bom_object_count(root_path):
        violations.append(_violation("bom_boundary", "unreviewed or invalid web-derived BOM object exists"))
    if _disallowed_bom_activity_count(root_path):
        violations.append(_violation("bom_boundary", "unreviewed or invalid BOM integration activity exists"))
    if _disallowed_claim_activity_count(root_path):
        violations.append(_violation("claim_boundary", "Claim integration flag was changed outside the controlled application"))
    passed = not violations
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "qualified_web_claim_count": qualified_count,
        "bom_eligible_claim_count": eligible_count,
        "process_boundary_restricted_count": process_restricted_count,
        "dry_run_bom_item_plan_count": len(plan.get("dry_run_bom_item_plans") or []),
        "dry_run_bom_item_plans": plan.get("dry_run_bom_item_plans", []),
        "excluded_claims": plan.get("excluded_claims", []),
        "actual_web_bom_object_count": actual_bom_count,
        "bom_integration_performed_count": bom_activity_count,
        "claim_bom_integration_performed_count": claim_activity_count,
        "direct_evidence_to_bom_violation_count": direct_count,
        "material_conflict_detected_count": len(plan.get("material_conflicts") or []),
        "warnings": _sanitize_issues(plan_validation.get("warnings", [])),
        "blocking_issues": [
            {
                "rule": item.get("field", "web_bom_integration_gate"),
                "message": item.get("message", "web BOM integration dry-run validation failed"),
                "object_id": item.get("object_id", ""),
                "blocking": True,
            }
            for item in _sanitize_issues(violations)
        ],
        "limitations": [
            "Step 39A is dry-run only and does not create BOM Items.",
            "Qualified web Claims are evaluated for future integration only.",
            "Actual web-derived BOM integration is deferred to Step 39B.",
        ],
        "next_recommended_step": "Codex Step 39B - Controlled Web BOM Integration Fixture",
    }
    return write_web_bom_integration_gate_report(root_path, report)


def write_web_bom_integration_gate_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Step 39A reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_bom_integration_gate_report",
                "audited_object_type": "Web BOM Integration Gate Report",
                "event": "web_bom_integration_gate_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "dry_run_bom_item_plan_count": report_data["dry_run_bom_item_plan_count"],
                    "actual_web_bom_object_count": report_data["actual_web_bom_object_count"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_bom_integration_gate",
                "reason": "Web BOM integration gate dry-run was evaluated without BOM object mutation.",
                "ordering_information": ordering,
                "component": "web_bom_integration_gate",
            },
        )
    except AuditRecorderError as error:
        raise WebBomIntegrationGateError(str(error)) from error
    return report_data


def _known_material_group(root: Path, material_name: str, material_claims: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    evidence_ids: list[str] = []
    for claim in material_claims:
        evidence_ids.extend(str(item) for item in _as_list(claim.get("supporting_evidence")))
    return {
        "material_status": "material_known",
        "material_name": material_name,
        "material_claims": [str(claim["object_id"]) for claim in material_claims],
        "material_evidence": sorted(set(evidence_ids)),
        "material_grade": "unknown",
        "material_composition": "unknown",
        "material_applicability": "unknown",
        "dry_run_only": True,
    }


def _unknown_material_group(reason: str) -> dict[str, Any]:
    return {
        "material_status": "material_unknown",
        "material_name": "UNKNOWN",
        "material_claims": [],
        "material_evidence": [],
        "material_grade": "unknown",
        "material_composition": "unknown",
        "material_unknown": {"unknown_reason": reason},
        "dry_run_only": True,
    }


def _append_evidence_violations(root: Path, evidence: Mapping[str, Any], claim_id: str, violations: list[dict[str, Any]]) -> None:
    if evidence.get("object_type") != "Evidence":
        violations.append(_violation("supporting_evidence", "support object must be Evidence", claim_id))
    if not str(evidence.get("object_id", "")).startswith("evidence_web_"):
        violations.append(_violation("supporting_evidence", "supporting Evidence must be converted web Evidence", claim_id))
    if not _has_text(evidence.get("review_decision_id")):
        violations.append(_violation("review_decision_id", "supporting Evidence must record review decision", claim_id))
    if not _has_text(evidence.get("source_id")):
        violations.append(_violation("source_id", "supporting Evidence must reference Source", claim_id))
    if _contains_boundary_term(evidence) or _claims_truth_authority(evidence):
        violations.append(_violation("supporting_evidence", "supporting Evidence violates boundary guardrails", claim_id))
    source_id = str(evidence.get("source_id", ""))
    if not source_id:
        return
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError):
        violations.append(_violation("source_id", "supporting Evidence Source does not exist", claim_id))
        return
    if not _is_qualified_cached_web_source(source):
        violations.append(_violation("source_id", "supporting Evidence must trace to qualified cached web Source", claim_id))


def _is_web_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("object_type") == "Claim"
        and (
            str(claim.get("object_id", "")).startswith("claim_web_")
            or str(claim.get("conversion_method", "")) == "structured_review_candidate_conversion"
        )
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


def _target_key(claim: Mapping[str, Any]) -> str:
    target = str(claim.get("target_object", "")).strip()
    if target:
        return target.lower()
    statement = str(claim.get("claim_statement", "")).lower()
    for marker in (" material is ", " exists"):
        if marker in statement:
            return statement.split(marker)[0].strip().split()[-1]
    return "unknown_item"


def _proposed_bom_id(target: str, claim: Mapping[str, Any]) -> str:
    claim_id = str(claim.get("object_id", ""))
    if "web_device_001" in claim_id:
        return f"item_web_device_001_{_slug(target)}"
    return f"item_web_{_slug(target)}"


def _proposed_item_role(target: str) -> str:
    return "enclosure_component" if target in {"housing", "cover", "enclosure"} else "unknown"


def _has_direct_evidence_support(item_plan: Mapping[str, Any]) -> bool:
    for field in DIRECT_SUPPORT_FIELDS:
        if field in item_plan and _has_non_empty(item_plan.get(field)):
            return True
    return False


def _maps_process_claim_to_bom_field(item_plan: Mapping[str, Any]) -> bool:
    text = json.dumps(item_plan, sort_keys=True).lower()
    if "claim_web" in text and "source_explicit_process_related" in text and "excluded_claims" not in text:
        return True
    for key in item_plan:
        if "process" in str(key).lower() and _has_non_empty(item_plan.get(key)):
            return True
    return False


def _contains_candidate_support(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(_contains_candidate_support(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_candidate_support(item) for item in value)
    text = str(value)
    return text.startswith("web_evidence_candidate_") or "web_evidence_candidate_" in text and "candidate_refs" not in text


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


def _claims_final_or_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    disallowed = ("final bom", "bom item created", "bom integration performed", "direct bom")
    return any(phrase in text for phrase in disallowed)


def _web_bom_object_count(root: Path | str) -> int:
    bom_dir = Path(root) / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    return sum(1 for path in bom_dir.glob("*.json") if path.stem.startswith("item_web") or "_web_" in path.stem or "web_device_001" in path.stem)


def _disallowed_web_bom_object_count(root: Path | str) -> int:
    bom_dir = Path(root) / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    count = 0
    for path in bom_dir.glob("*.json"):
        if not (path.stem.startswith("item_web") or "_web_" in path.stem or "web_device_001" in path.stem):
            continue
        if not _is_allowed_controlled_web_bom_item(_read_json(path)):
            count += 1
    return count


def _bom_activity_count(root: Path | str) -> int:
    count = 0
    for store in ("review", "claim"):
        store_dir = Path(root) / "stores" / store
        if not store_dir.exists():
            continue
        for path in store_dir.glob("*.json"):
            data = _read_json(path)
            if data.get("bom_integration_performed") is True or data.get("bom_item_created") is True:
                count += 1
    return count


def _disallowed_bom_activity_count(root: Path | str) -> int:
    count = 0
    review_dir = Path(root) / "stores" / "review"
    if not review_dir.exists():
        return count
    for path in review_dir.glob("*.json"):
        data = _read_json(path)
        if not (data.get("bom_integration_performed") is True or data.get("bom_item_created") is True):
            continue
        if not _is_allowed_controlled_web_bom_application(data):
            count += 1
    return count


def _disallowed_claim_activity_count(root: Path | str) -> int:
    count = 0
    claim_dir = Path(root) / "stores" / "claim"
    if not claim_dir.exists():
        return count
    for path in claim_dir.glob("*.json"):
        data = _read_json(path)
        if data.get("bom_integration_performed") is True and not _is_allowed_controlled_integrated_claim(data):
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
        and CONTROLLED_MATERIAL_EVIDENCE_ID in _as_list(group.get("material_evidence"))
        and not _has_direct_evidence_support(data)
        and not _contains_candidate_support(data)
        and not _maps_process_claim_to_bom_field(data)
        and not _claims_truth_authority(data)
        and not _contains_boundary_term(data)
    )


def _is_allowed_controlled_web_bom_application(data: Mapping[str, Any]) -> bool:
    return (
        data.get("object_type") == "Review Application"
        and data.get("object_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and CONTROLLED_WEB_BOM_ITEM_ID in _as_list(data.get("created_bom_items"))
        and data.get("direct_evidence_to_bom_performed") is False
        and data.get("conflict_resolution_performed") is False
        and data.get("unknown_closure_performed") is False
        and not _contains_boundary_term(data)
        and not _claims_truth_authority(data)
    )


def _is_allowed_controlled_integrated_claim(data: Mapping[str, Any]) -> bool:
    return (
        data.get("object_type") == "Claim"
        and data.get("object_id") in {CONTROLLED_ITEM_CLAIM_ID, CONTROLLED_MATERIAL_CLAIM_ID}
        and data.get("status") == "qualified"
        and data.get("qualification_status") == "qualified"
        and data.get("web_claim_qualification_gate") == QUALIFICATION_GATE_VALUE
        and data.get("bom_integration_performed") is True
        and data.get("bom_integration_decision_id") == CONTROLLED_WEB_BOM_DECISION_ID
        and data.get("bom_integration_application_id") == CONTROLLED_WEB_BOM_APPLICATION_ID
        and CONTROLLED_WEB_BOM_ITEM_ID in _as_list(data.get("integrated_bom_items"))
        and not _contains_boundary_term(data)
        and not _claims_truth_authority(data)
    )


def _direct_evidence_violation_count(plan: Mapping[str, Any]) -> int:
    count = 0
    for item_plan in _as_list(plan.get("dry_run_bom_item_plans")):
        if isinstance(item_plan, Mapping) and _has_direct_evidence_support(item_plan):
            count += 1
    return count


def _list_claim_ids(root: Path) -> list[str]:
    try:
        return list_objects(root, CLAIM_STORE)
    except ObjectStoreError as error:
        raise WebBomIntegrationGateError(str(error)) from error


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _validation_report(violations: Sequence[Mapping[str, Any]], warnings: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"passed": not violations, "violations": list(violations), "warnings": list(warnings)}


def _eligibility_report(
    passed: bool,
    eligible: bool,
    reason: str,
    violations: Sequence[Mapping[str, Any]],
    warnings: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "passed": passed,
        "eligible": eligible,
        "reason": reason,
        "violations": _sanitize_issues(violations),
        "warnings": _sanitize_issues(warnings),
    }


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


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _normalize_ids(values: Sequence[str] | str | None) -> list[str]:
    if values is None:
        return []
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


def _slug(value: str) -> str:
    slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in value).strip("_")
    return slug or "unknown"


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_bom_integration_gate_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web BOM Integration Gate Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/claim, stores/evidence, stores/source",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- qualified_web_claim_count: {report['qualified_web_claim_count']}",
        f"- bom_eligible_claim_count: {report['bom_eligible_claim_count']}",
        f"- process_boundary_restricted_count: {report['process_boundary_restricted_count']}",
        f"- dry_run_bom_item_plan_count: {report['dry_run_bom_item_plan_count']}",
        f"- actual_web_bom_object_count: {report['actual_web_bom_object_count']}",
        f"- bom_integration_performed_count: {report['bom_integration_performed_count']}",
        f"- claim_bom_integration_performed_count: {report['claim_bom_integration_performed_count']}",
        f"- direct_evidence_to_bom_violation_count: {report['direct_evidence_to_bom_violation_count']}",
        f"- material_conflict_detected_count: {report['material_conflict_detected_count']}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Dry-run Plans",
    ]
    plans = report.get("dry_run_bom_item_plans") or []
    if not plans:
        lines.append("- None.")
    for plan in plans:
        material = plan.get("proposed_material_field_group", {}) if isinstance(plan, Mapping) else {}
        lines.append(f"- {plan.get('proposed_bom_item_id', '')}: {plan.get('proposed_item_name', '')}; material={material.get('material_name', 'UNKNOWN')}; dry_run_only=true")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('object_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run web BOM integration dry-run gate.")
    parser.add_argument("--root", default=".", help="Repository root.")
    root_parent = argparse.ArgumentParser(add_help=False)
    root_parent.add_argument("--root", default=".", help="Repository root.")
    subparsers = parser.add_subparsers(dest="command")

    dry_run_parser = subparsers.add_parser("dry-run", parents=[root_parent], help="Print a dry-run BOM integration plan.")
    dry_run_parser.add_argument("--claim-id", action="append", dest="claim_ids", help="Optional qualified web Claim id to include.")
    subparsers.add_parser("gate-check", parents=[root_parent], help="Write dry-run gate reports.")
    subparsers.add_parser("list-eligible-claims", parents=[root_parent], help="List eligible qualified web Claims.")

    args = parser.parse_args(argv)
    if args.command == "dry-run":
        print(json.dumps(build_web_bom_integration_dry_run_plan(args.root, getattr(args, "claim_ids", None)), indent=2))
        return 0
    if args.command == "gate-check":
        report = run_web_bom_integration_gate_check(args.root)
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] else 1
    if args.command == "list-eligible-claims":
        rows = []
        for claim in load_qualified_web_claims(args.root):
            result = validate_web_claim_bom_eligibility(args.root, str(claim["object_id"]))
            rows.append({"claim_id": claim["object_id"], "eligible": result["eligible"], "reason": result["reason"]})
        print(json.dumps(rows, indent=2))
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Run the complete operator-guided mock-search workflow in isolation."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event, list_audit_events
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.live_search_adapter import get_live_search_adapter_config
from scripts.policy_validator import scan_forbidden_patterns
from scripts.search_bom_integration_cli import (
    build_bom_integration_decision,
    build_bom_integration_plan,
    execute_confirmed_bom_integration,
    write_confirmed_bom_integration_decision,
)
from scripts.search_candidate_conversion_cli import execute_confirmed_conversion
from scripts.search_candidate_review_cli import build_review_packet_plan, execute_confirmed_review_packet_creation
from scripts.search_claim_candidate_cli import build_claim_candidate_generation_plan, execute_confirmed_claim_candidate_generation
from scripts.search_claim_qualification_cli import (
    build_claim_qualification_decision,
    build_claim_qualification_plan,
    execute_confirmed_claim_qualification,
    write_confirmed_claim_qualification_decision,
)
from scripts.search_evidence_candidate_cli import build_evidence_candidate_extraction_plan, execute_confirmed_evidence_candidate_extraction
from scripts.search_review_decision_cli import (
    apply_candidate_decision_updates,
    build_decision_template,
    build_review_decision_plan,
    write_confirmed_review_decision,
)
from scripts.search_source_cache_cli import build_mock_cache_plan, execute_confirmed_mock_cache
from scripts.search_source_qualification_cli import apply_confirmed_qualification, build_qualification_plan
from scripts.search_source_registration_cli import build_source_registration_plan, register_selected_candidate
from scripts.validation_runner import run_validators
from scripts.view_generator import generate_views
from scripts.web_fetch_adapter import get_fetch_adapter_config
from scripts.web_search_result_adapter import (
    build_search_result_candidates,
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
    validate_mock_search_results_payload,
)
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_demo_closure import run_web_search_demo_closure
from scripts.web_search_mock_release_check import run_web_search_mock_release_check
from scripts.web_v0_2_release_check import run_web_v0_2_release_check
from scripts.live_search_adapter import run_live_search_adapter_check


REPORT_JSON = "operator_search_to_bom_demo_report.json"
REPORT_MD = "operator_search_to_bom_demo_report.md"
DEMO_ID = "operator_search_to_bom_demo_001"
SEARCH_PACKET_ID = "web_source_candidate_packet_operator_demo_001"
SELECTED_CANDIDATE_ID = f"{SEARCH_PACKET_ID}_candidate_001"
SOURCE_ID = "source_web_search_registration_operator_demo_001"
CACHE_ID = "web_cache_artifact_source_web_search_registration_operator_demo_001_000001"
SOURCE_QUALIFICATION_ID = "source_qualification_operator_demo_001"
EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_search_operator_demo_001"
CLAIM_PACKET_ID = "web_claim_candidate_packet_search_operator_demo_001"
REVIEW_PACKET_ID = "web_candidate_review_packet_search_operator_demo_001"
REVIEW_DECISION_ID = "web_candidate_review_decision_search_operator_demo_001"
QUALIFICATION_DECISION_ID = "web_claim_qualification_decision_search_operator_demo_001"
BOM_DECISION_ID = "web_bom_integration_decision_search_operator_demo_001"
BOM_ITEM_ID = "item_web_search_operator_demo_housing"

EVIDENCE_IDS = {
    "item": "evidence_web_operator_demo_housing_exists",
    "material": "evidence_web_operator_demo_housing_material_abs",
    "process": "evidence_web_operator_demo_process_wording",
}
CLAIM_IDS = {
    "item": "claim_web_operator_demo_housing_exists",
    "material": "claim_web_operator_demo_housing_material_abs",
    "process": "claim_web_operator_demo_source_explicit_process_related",
}
FORBIDDEN_VIEW_TERMS = (
    "selected" + "_process",
    "recommended" + "_process",
    "manufacturing" + "_feasibility",
    "reliability" + "_score",
    "source" + "_of" + "_truth true",
)
ROOT_KNOWLEDGE_STORES = ("source", "evidence", "claim", "bom", "review", "lifecycle")


class OperatorSearchToBomDemoError(ValueError):
    """Raised when an isolated demo stage violates a required boundary."""


def run_operator_search_to_bom_demo(root: Path | str) -> dict[str, Any]:
    """Run the isolated workflow and persist only its root closure report."""
    root_path = Path(root).resolve()
    before = _snapshot_root_knowledge(root_path)
    report = run_demo_in_isolated_workspace(root_path)
    after = _snapshot_root_knowledge(root_path)
    root_unchanged = before == after
    report["root_store_mutation_check"] = {
        "passed": root_unchanged,
        "stores_checked": list(ROOT_KNOWLEDGE_STORES),
    }
    if not root_unchanged:
        report["blocking_issues"].append(_issue("root_store_mutation", "isolated demo changed repository-root knowledge stores"))
    baseline = _check_root_baseline(root_path)
    report["baseline_checks"] = baseline
    if not baseline["passed"]:
        report["blocking_issues"].extend(baseline["blocking_issues"])
    report["passed"] = not report["blocking_issues"]
    report["status"] = "passed" if report["passed"] else "failed"
    return write_operator_search_to_bom_demo_report(root_path, report)


def run_demo_in_isolated_workspace(root: Path | str) -> dict[str, Any]:
    """Create a temporary root, run all explicit stages, and discard it."""
    source_root = Path(root).resolve()
    with TemporaryDirectory(prefix="evidence_bom_operator_demo_") as temp_dir:
        temp_root = Path(temp_dir)
        _prepare_isolated_workspace(source_root, temp_root)
        report = _run_isolated_stages(temp_root)
        report["operator_confirmation_checks"] = verify_operator_confirmation_boundaries(temp_root)
        report["traceability_checks"] = verify_traceability_chain(temp_root)
        report["process_boundary_checks"] = verify_process_boundary(temp_root)
        report["generated_view_checks"] = verify_generated_bom_view(temp_root)
        stage_verification = verify_demo_stage_results(temp_root)
        report["stage_verification"] = stage_verification
        for check in (
            report["operator_confirmation_checks"], report["traceability_checks"],
            report["process_boundary_checks"], report["generated_view_checks"], stage_verification,
        ):
            if not check["passed"]:
                report["blocking_issues"].extend(check.get("blocking_issues", []))
        report["passed"] = not report["blocking_issues"]
        report["status"] = "passed" if report["passed"] else "failed"
        return report


def _run_isolated_stages(temp_root: Path) -> dict[str, Any]:
    stage_results: dict[str, Any] = {}
    blocked_checks: dict[str, Any] = {}

    payload = load_mock_search_results(temp_root, "fixtures/web_search_mock_001/search_results.json")
    payload_validation = validate_mock_search_results_payload(payload)
    search_candidates = build_search_result_candidates(temp_root, payload)
    _require(payload_validation["passed"] and len(search_candidates) >= 2, "mock search payload did not produce at least two valid candidates")
    search_packet = convert_search_results_to_web_source_candidate_packet(temp_root, payload, SEARCH_PACKET_ID)
    stage_results["mock_search"] = _stage(True, len(search_candidates), "candidate-only local search payload validated")

    registration_plan = build_source_registration_plan(temp_root, SEARCH_PACKET_ID, SELECTED_CANDIDATE_ID, SOURCE_ID)
    blocked_checks["source_registration"] = _blocked_without_mutation(temp_root, lambda: register_selected_candidate(temp_root, registration_plan))
    registration = register_selected_candidate(temp_root, registration_plan, True)
    _require(registration["passed"], "confirmed Source registration failed")
    stage_results["source_registration"] = _stage(True, 1, "one explicitly selected candidate registered")

    cache_plan = build_mock_cache_plan(temp_root, SOURCE_ID, "fixtures/web_device_001_candidate_conversion/saved_webpage.txt", CACHE_ID)
    blocked_checks["cache"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_mock_cache(temp_root, cache_plan))
    cache_result = execute_confirmed_mock_cache(temp_root, cache_plan, True)
    _require(cache_result["passed"], "confirmed local cache capture failed")
    stage_results["cache"] = _stage(True, 1, "operator-supplied local content cached with provenance")

    source_qualification_plan = build_qualification_plan(
        temp_root, SOURCE_ID, SOURCE_QUALIFICATION_ID,
        "Cached content matches the selected device and its provenance is captured.",
    )
    blocked_checks["source_qualification"] = _blocked_without_mutation(temp_root, lambda: apply_confirmed_qualification(temp_root, source_qualification_plan))
    source_qualification = apply_confirmed_qualification(temp_root, source_qualification_plan, True)
    _require(source_qualification["passed"], "confirmed Source qualification failed")
    stage_results["source_qualification"] = _stage(True, 1, "cached Source explicitly qualified")

    evidence_plan = build_evidence_candidate_extraction_plan(temp_root, SOURCE_ID, EVIDENCE_PACKET_ID, ["housing", "material"])
    blocked_checks["evidence_candidate_extraction"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_evidence_candidate_extraction(temp_root, evidence_plan))
    evidence_result = execute_confirmed_evidence_candidate_extraction(temp_root, evidence_plan, True)
    _require(evidence_result["passed"], "confirmed Evidence Candidate extraction failed")
    evidence_packet = _read_json(temp_root / "stores" / "lifecycle" / f"{EVIDENCE_PACKET_ID}.json")
    stage_results["evidence_candidates"] = _stage(True, len(evidence_packet["candidates"]), "verbatim location-preserving candidates extracted")

    claim_plan = build_claim_candidate_generation_plan(temp_root, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID)
    blocked_checks["claim_candidate_generation"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_claim_candidate_generation(temp_root, claim_plan))
    claim_result = execute_confirmed_claim_candidate_generation(temp_root, claim_plan, True)
    _require(claim_result["passed"], "confirmed Claim Candidate generation failed")
    claim_packet = _read_json(temp_root / "stores" / "lifecycle" / f"{CLAIM_PACKET_ID}.json")
    stage_results["claim_candidates"] = _stage(True, len(claim_packet["candidates"]), "deterministic candidate mapping completed")

    review_plan = build_review_packet_plan(temp_root, EVIDENCE_PACKET_ID, CLAIM_PACKET_ID, REVIEW_PACKET_ID)
    blocked_checks["review_packet"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_review_packet_creation(temp_root, review_plan))
    review_result = execute_confirmed_review_packet_creation(temp_root, review_plan, True)
    _require(review_result["passed"], "confirmed Review Packet creation failed")
    stage_results["review_packet"] = _stage(True, 1, "pending structured Review Packet created")

    decision_plan = build_review_decision_plan(
        temp_root, REVIEW_PACKET_ID, REVIEW_DECISION_ID, "operator",
        "Candidate excerpts and proposed Claims match the cached qualified Source.",
    )
    decision = _build_all_accepted_decision(temp_root, decision_plan)
    blocked_checks["review_decision"] = _blocked_without_mutation(temp_root, lambda: write_confirmed_review_decision(temp_root, decision))
    decision_result = write_confirmed_review_decision(temp_root, decision, True)
    _require(decision_result["passed"], "confirmed Review Decision recording failed")
    stage_results["review_decision"] = _stage(True, 1, "all candidates explicitly accepted for conversion")

    blocked_checks["candidate_conversion"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_conversion(temp_root, REVIEW_DECISION_ID))
    conversion = execute_confirmed_conversion(temp_root, REVIEW_DECISION_ID, True)
    _require(conversion["passed"], "confirmed candidate conversion failed")
    prequalification_statuses = [_read_json(temp_root / "stores" / "claim" / f"{claim_id}.json").get("status") for claim_id in CLAIM_IDS.values()]
    stage_results["candidate_conversion"] = _stage(True, conversion["converted_claim_count"], "formal candidate Evidence and unqualified Claims created")

    claim_ids = list(CLAIM_IDS.values())
    qualification_plan = build_claim_qualification_plan(
        temp_root, claim_ids, QUALIFICATION_DECISION_ID, "operator",
        "Reviewed converted Claims have complete formal Evidence and Source provenance traceability.",
    )
    qualification_decision = build_claim_qualification_decision(temp_root, qualification_plan)
    blocked_checks["claim_qualification_decision"] = _blocked_without_mutation(temp_root, lambda: write_confirmed_claim_qualification_decision(temp_root, qualification_decision))
    qualification_decision_result = write_confirmed_claim_qualification_decision(temp_root, qualification_decision, True)
    _require(qualification_decision_result["passed"], "confirmed Claim qualification decision failed")
    blocked_checks["claim_qualification_application"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_claim_qualification(temp_root, QUALIFICATION_DECISION_ID))
    qualification = execute_confirmed_claim_qualification(temp_root, QUALIFICATION_DECISION_ID, True)
    _require(qualification["passed"], "confirmed Claim qualification application failed")
    stage_results["claim_qualification"] = _stage(True, qualification["qualified_claim_count"], "converted Claims qualified separately")

    bom_plan = build_bom_integration_plan(
        temp_root, BOM_ITEM_ID, CLAIM_IDS["item"], CLAIM_IDS["material"], BOM_DECISION_ID,
        "operator", "Qualified item and material Claims support one controlled housing BOM Item.",
    )
    bom_decision = build_bom_integration_decision(temp_root, bom_plan)
    blocked_checks["bom_integration_decision"] = _blocked_without_mutation(temp_root, lambda: write_confirmed_bom_integration_decision(temp_root, bom_decision))
    bom_decision_result = write_confirmed_bom_integration_decision(temp_root, bom_decision, True)
    _require(bom_decision_result["passed"], "confirmed BOM integration decision failed")
    blocked_checks["bom_integration_application"] = _blocked_without_mutation(temp_root, lambda: execute_confirmed_bom_integration(temp_root, BOM_DECISION_ID))
    integration = execute_confirmed_bom_integration(temp_root, BOM_DECISION_ID, True)
    _require(integration["passed"], "confirmed BOM integration application failed")
    generate_views(temp_root)
    stage_results["bom_integration"] = _stage(True, 1, "one Claim-supported BOM Item integrated")
    stage_results["generated_view"] = _stage(True, 1, "Evidence BOM view regenerated from object stores")

    state = {
        "blocked_action_checks": blocked_checks,
        "prequalification_claim_statuses": prequalification_statuses,
        "search_result_candidate_count": len(search_candidates),
        "selected_candidate_id": SELECTED_CANDIDATE_ID,
        "conversion_application_id": conversion.get("application_id", ""),
        "qualification_application_id": qualification.get("application_id", ""),
        "bom_application_id": integration.get("application_id", ""),
    }
    (temp_root / "views" / "operator_demo_internal_state.json").write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    item = _read_json(temp_root / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    process_claim = _read_json(temp_root / "stores" / "claim" / f"{CLAIM_IDS['process']}.json")
    return {
        "status": "passed", "passed": True, "demo_id": DEMO_ID, "isolated_workspace_used": True,
        "stage_results": stage_results, "blocked_action_checks": blocked_checks,
        "search_result_candidate_count": len(search_candidates), "selected_candidate_id": SELECTED_CANDIDATE_ID,
        "registered_source_count": _json_count(temp_root, "stores/source"),
        "cache_artifact_count": len(list((temp_root / "sources" / "web_cache").glob("*.json"))),
        "evidence_candidate_count": len(evidence_packet["candidates"]), "claim_candidate_count": len(claim_packet["candidates"]),
        "review_packet_count": 1, "review_decision_count": 1,
        "converted_evidence_count": _json_count(temp_root, "stores/evidence"), "converted_claim_count": _json_count(temp_root, "stores/claim"),
        "converted_claims_initially_unqualified": all(status != "qualified" for status in prequalification_statuses),
        "qualified_claim_count": sum(_read_json(path).get("status") == "qualified" for path in (temp_root / "stores" / "claim").glob("*.json")),
        "created_bom_item_count": _json_count(temp_root, "stores/bom"),
        "material_status": item["material_field_group"]["material_status"], "material_name": item["material_field_group"]["material_name"],
        "process_boundary_preserved": process_claim.get("bom_integration_eligible") is False,
        "direct_evidence_to_bom_violation_count": integration.get("direct_evidence_to_bom_violation_count", 0),
        "live_search_performed": False, "live_fetch_performed": False, "network_access_performed": False,
        "warnings": [], "blocking_issues": [],
        "limitations": ["The demo uses local mock search metadata and local cached content only.", "Generated views are projections and are not truth stores."],
        "next_recommended_step": "Run the operator workflow release check before any real-search enablement decision.",
    }


def verify_demo_stage_results(temp_root: Path | str) -> dict[str, Any]:
    root = Path(temp_root)
    issues: list[dict[str, Any]] = []
    source = _read_json(root / "stores" / "source" / f"{SOURCE_ID}.json")
    evidence_packet = _read_json(root / "stores" / "lifecycle" / f"{EVIDENCE_PACKET_ID}.json")
    claim_packet = _read_json(root / "stores" / "lifecycle" / f"{CLAIM_PACKET_ID}.json")
    review = _read_json(root / "stores" / "review" / f"{REVIEW_PACKET_ID}.json")
    item = _read_json(root / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    expected_source = {"object_type": "Source", "source_type": "webpage", "source_origin": "web_source_candidate", "cache_status": "cached", "qualification_status": "qualified_for_evidence_candidate_extraction"}
    for field, value in expected_source.items():
        if source.get(field) != value: issues.append(_issue(field, f"Source must have {field}={value!r}"))
    if evidence_packet.get("candidate_type") != "web_evidence_candidate" or len(evidence_packet.get("candidates", [])) < 2: issues.append(_issue("evidence_candidates", "valid Evidence Candidate packet is required"))
    if claim_packet.get("candidate_type") != "web_claim_candidate" or len(claim_packet.get("candidates", [])) < 2: issues.append(_issue("claim_candidates", "valid Claim Candidate packet is required"))
    if review.get("status") != "pending_review" or review.get("conversion_allowed") is not False: issues.append(_issue("review_packet", "Review Packet boundary is invalid"))
    if _json_count(root, "stores/source") != 1 or _json_count(root, "stores/bom") != 1: issues.append(_issue("object_counts", "demo must create exactly one Source and one BOM Item"))
    if item.get("supporting_claims") != [CLAIM_IDS["item"]]: issues.append(_issue("supporting_claims", "BOM structural support must contain only the item Claim"))
    state = _read_json(root / "views" / "operator_demo_internal_state.json")
    if any(status == "qualified" for status in state.get("prequalification_claim_statuses", [])): issues.append(_issue("stage_separation", "converted Claims were qualified before the qualification stage"))
    return _check_result(issues)


def verify_operator_confirmation_boundaries(temp_root: Path | str) -> dict[str, Any]:
    state = _read_json(Path(temp_root) / "views" / "operator_demo_internal_state.json")
    checks = state.get("blocked_action_checks", {})
    expected = {"source_registration", "cache", "source_qualification", "evidence_candidate_extraction", "claim_candidate_generation", "review_packet", "review_decision", "candidate_conversion", "claim_qualification_decision", "claim_qualification_application", "bom_integration_decision", "bom_integration_application"}
    issues = [_issue("blocked_actions", f"missing blocked check: {name}") for name in sorted(expected - set(checks))]
    for name, check in checks.items():
        if not check.get("passed"): issues.append(_issue(name, "unconfirmed action was not blocked without mutation"))
    return {**_check_result(issues), "blocked_stage_count": sum(bool(item.get("passed")) for item in checks.values()), "checks": checks}


def verify_traceability_chain(temp_root: Path | str) -> dict[str, Any]:
    root = Path(temp_root); issues: list[dict[str, Any]] = []
    item = _read_json(root / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    source = _read_json(root / "stores" / "source" / f"{SOURCE_ID}.json")
    cache = _read_json(root / "sources" / "web_cache" / f"{CACHE_ID}.json")
    packet = _read_json(root / "stores" / "lifecycle" / f"{SEARCH_PACKET_ID}.json")
    item_claim = _read_json(root / "stores" / "claim" / f"{CLAIM_IDS['item']}.json")
    material_claim = _read_json(root / "stores" / "claim" / f"{CLAIM_IDS['material']}.json")
    material_evidence_id = item.get("material_field_group", {}).get("material_evidence", [""])[0]
    material_evidence = _read_json(root / "stores" / "evidence" / f"{material_evidence_id}.json")
    conditions = {
        "bom_to_qualified_claim": item_claim.get("status") == "qualified" and CLAIM_IDS["item"] in item.get("supporting_claims", []),
        "claim_to_formal_evidence": bool(item_claim.get("supporting_evidence")),
        "evidence_to_source": material_evidence.get("source_id") == SOURCE_ID,
        "source_to_cache": source.get("latest_cache_artifact") == CACHE_ID and cache.get("source_id") == SOURCE_ID,
        "source_to_candidate": source.get("candidate_packet_id") == SEARCH_PACKET_ID and source.get("candidate_id") == SELECTED_CANDIDATE_ID,
        "candidate_to_search_result": any(item.get("candidate_id") == SELECTED_CANDIDATE_ID and item.get("search_result_candidate_id") for item in packet.get("candidates", [])),
        "material_chain": material_claim.get("status") == "qualified" and material_evidence_id in material_claim.get("supporting_evidence", []) and bool(material_evidence.get("source_location")),
    }
    for name, passed in conditions.items():
        if not passed: issues.append(_issue(name, "traceability link is incomplete"))
    return {**_check_result(issues), "checks": conditions}


def verify_process_boundary(temp_root: Path | str) -> dict[str, Any]:
    root = Path(temp_root); issues: list[dict[str, Any]] = []
    process_claim = _read_json(root / "stores" / "claim" / f"{CLAIM_IDS['process']}.json")
    item = _read_json(root / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    serialized = json.dumps(item, sort_keys=True)
    if process_claim.get("object_type") != "Claim" or process_claim.get("claim_type") != "source-explicit process-related": issues.append(_issue("process_claim", "process wording must remain a normal source-explicit Claim"))
    if process_claim.get("bom_integration_eligible") is not False or process_claim.get("bom_integration_performed") is not False: issues.append(_issue("process_eligibility", "process Claim must remain excluded from BOM integration"))
    for term in FORBIDDEN_VIEW_TERMS[:-1]:
        if term in serialized: issues.append(_issue("process_field", f"BOM contains forbidden field {term}"))
    return _check_result(issues)


def verify_generated_bom_view(temp_root: Path | str) -> dict[str, Any]:
    view_path = Path(temp_root) / "views" / "evidence_bom_view.md"
    content = view_path.read_text(encoding="utf-8") if view_path.is_file() else ""
    required = (BOM_ITEM_ID, "housing", "material_known", "ABS", CLAIM_IDS["material"], EVIDENCE_IDS["material"], CLAIM_IDS["item"])
    issues = [_issue("generated_view", f"generated Evidence BOM view is missing {value}") for value in required if value not in content]
    lower = content.lower()
    for term in FORBIDDEN_VIEW_TERMS:
        if term.lower() in lower: issues.append(_issue("generated_view", f"generated view contains forbidden marker {term}"))
    return {**_check_result(issues), "view_path": "views/evidence_bom_view.md", "required_values": list(required)}


def write_operator_search_to_bom_demo_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write JSON/Markdown closure reports and one append-only root audit event."""
    root_path = Path(root); views = root_path / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_markdown(data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(root_path, {
            "object_type": "Audit Event", "object_id": audit_id, "status": "recorded",
            "audited_object": "operator_search_to_bom_demo_report",
            "audited_object_type": "Operator Search-to-BOM Demo Report",
            "event": "operator_search_to_bom_demo_closure_run",
            "prior_state": {"report": "not_written_in_this_run"},
            "resulting_state": {"status": data["status"], "demo_id": data["demo_id"], "created_bom_item_count": data.get("created_bom_item_count", 0)},
            "trigger": "run_operator_search_to_bom_demo", "reason": "The isolated operator-guided mock search-to-BOM workflow closure was checked.",
            "ordering_information": ordering, "component": "run_operator_search_to_bom_demo",
        })
    except AuditRecorderError as error:
        raise OperatorSearchToBomDemoError(str(error)) from error
    return data


def _build_all_accepted_decision(root: Path, plan: Mapping[str, Any]) -> dict[str, Any]:
    template = build_decision_template(root, plan)
    evidence_updates = []
    evidence_target_by_candidate: dict[str, str] = {}
    for entry in template["evidence_candidate_decisions"]:
        candidate_id = str(entry["evidence_candidate_id"])
        candidate = _candidate_by_id(root, EVIDENCE_PACKET_ID, candidate_id)
        target = EVIDENCE_IDS[_candidate_kind(candidate.get("excerpt_text", ""))]
        evidence_target_by_candidate[candidate_id] = target
        updated = dict(entry); updated.update({"decision": "accept_for_conversion", "rationale": "Verbatim excerpt, location, hash, and Source provenance were reviewed.", "target_evidence_object_id": target, "conversion_allowed": True}); evidence_updates.append(updated)
    claim_updates = []
    for entry in template["claim_candidate_decisions"]:
        candidate = _review_claim_candidate(root, str(entry["claim_candidate_id"]))
        kind = _claim_kind(candidate)
        updated = dict(entry); updated.update({"decision": "accept_for_conversion", "rationale": "Proposed Claim matches accepted Evidence Candidate support.", "target_claim_object_id": CLAIM_IDS[kind], "conversion_allowed": True})
        claim_updates.append(updated)
    return apply_candidate_decision_updates(template, evidence_updates, claim_updates)


def _prepare_isolated_workspace(source_root: Path, temp_root: Path) -> None:
    for store in ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review", "lifecycle", "audit"):
        (temp_root / "stores" / store).mkdir(parents=True, exist_ok=True)
    for directory in ("sources/web_cache", "extracted", "views", "policies", "fixtures/web_search_mock_001", "fixtures/web_device_001_candidate_conversion"):
        (temp_root / directory).mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_root / "policies" / "forbidden_terms.md", temp_root / "policies" / "forbidden_terms.md")
    shutil.copy2(source_root / "fixtures" / "web_search_mock_001" / "search_results.json", temp_root / "fixtures" / "web_search_mock_001" / "search_results.json")
    shutil.copy2(source_root / "fixtures" / "web_device_001_candidate_conversion" / "saved_webpage.txt", temp_root / "fixtures" / "web_device_001_candidate_conversion" / "saved_webpage.txt")


def _blocked_without_mutation(root: Path, operation: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
    before = _snapshot_tree(root)
    result = dict(operation())
    after = _snapshot_tree(root)
    return {"passed": result.get("status") == "blocked" and before == after, "status": result.get("status", "unknown"), "mutation_count": len(set(before) ^ set(after)) + sum(before.get(key) != after.get(key) for key in set(before) & set(after))}


def _check_root_baseline(root: Path) -> dict[str, Any]:
    with TemporaryDirectory(prefix="evidence_bom_operator_baseline_") as temp_dir:
        baseline_root = Path(temp_dir) / "workspace"
        shutil.copytree(root, baseline_root, ignore=shutil.ignore_patterns(".git", ".venv", "__pycache__", "*.pyc"))
        checks: dict[str, bool] = {
            "policy_validator": bool(scan_forbidden_patterns(baseline_root).get("passed")),
            "validation_runner": bool(run_validators(baseline_root).get("passed")),
            "audit_replay": bool(replay_audit(baseline_root).get("passed")),
            "fast_profile": bool(run_fast_checks(baseline_root).get("passed")),
            "web_profile": bool(run_web_checks(baseline_root).get("passed")),
            "acceptance_profile": bool(run_acceptance_checks(baseline_root).get("passed")),
            "mock_search_release": bool(run_web_search_mock_release_check(baseline_root, include_baseline=False).get("passed")),
            "search_demo_closure": bool(run_web_search_demo_closure(baseline_root, include_baseline=False).get("passed")),
            "live_search_adapter": bool(run_live_search_adapter_check(baseline_root).get("passed")),
            "web_fetch_adapter": bool(run_web_fetch_adapter_check(baseline_root).get("passed")),
            "web_v0_2_release": bool(run_web_v0_2_release_check(baseline_root, include_baseline=False).get("passed")),
            "live_search_disabled": not bool(get_live_search_adapter_config(baseline_root).get("live_search_enabled")),
            "live_fetch_disabled": not bool(get_fetch_adapter_config(baseline_root).get("live_fetch_enabled")),
        }
    issues = [_issue(name, "repository baseline check is not passing") for name, passed in checks.items() if not passed]
    return {**_check_result(issues), "checks": checks}


def _snapshot_root_knowledge(root: Path) -> dict[str, dict[str, str]]:
    return {store: _snapshot_tree(root / "stores" / store) for store in ROOT_KNOWLEDGE_STORES} | {"web_cache": _snapshot_tree(root / "sources" / "web_cache"), "extracted": _snapshot_tree(root / "extracted")}


def _snapshot_tree(root: Path) -> dict[str, str]:
    if not root.exists(): return {}
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(root.rglob("*")) if path.is_file()}


def _candidate_by_id(root: Path, packet_id: str, candidate_id: str) -> dict[str, Any]:
    packet = _read_json(root / "stores" / "lifecycle" / f"{packet_id}.json")
    return next(dict(item) for item in packet.get("candidates", []) if item.get("candidate_id") == candidate_id)


def _review_claim_candidate(root: Path, candidate_id: str) -> dict[str, Any]:
    packet = _read_json(root / "stores" / "review" / f"{REVIEW_PACKET_ID}.json")
    return next(dict(item) for item in packet.get("claim_candidates", []) if item.get("claim_candidate_id") == candidate_id)


def _candidate_kind(text: str) -> str:
    lower = text.lower()
    if "injection molded" in lower: return "process"
    if "material is abs" in lower: return "material"
    return "item"


def _claim_kind(candidate: Mapping[str, Any]) -> str:
    claim_type = str(candidate.get("proposed_claim_type", ""))
    if claim_type == "material": return "material"
    if claim_type == "source-explicit process-related": return "process"
    return "item"


def _json_count(root: Path, relative: str) -> int:
    return len(list((root / relative).glob("*.json")))


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _stage(passed: bool, count: int, detail: str) -> dict[str, Any]:
    return {"passed": passed, "count": count, "detail": detail}


def _check_result(issues: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    return {"passed": not issues, "blocking_issues": [dict(item) for item in issues]}


def _issue(rule: str, message: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "blocking": True}


def _require(condition: bool, message: str) -> None:
    if not condition: raise OperatorSearchToBomDemoError(message)


def _next_audit_id(root: Path) -> tuple[str, int]:
    events = list_audit_events(root); ordering = max((int(item["ordering_information"]) for item in events if isinstance(item.get("ordering_information"), int)), default=0) + 1
    base = "audit_operator_search_to_bom_demo_closure_run"; suffix = sum(1 for item in events if str(item.get("object_id", "")).startswith(base)) + 1
    return f"{base}_{suffix:06d}", ordering


def _markdown(report: Mapping[str, Any]) -> str:
    stages = report.get("stage_results", {})
    lines = ["# Operator Search-to-BOM Demo Closure Report", "", f"- Status: `{report.get('status')}`", f"- Isolated workspace used: `{str(report.get('isolated_workspace_used')).lower()}`", f"- Blocked stages: `{report.get('operator_confirmation_checks', {}).get('blocked_stage_count', 0)}`", f"- Registered Sources: `{report.get('registered_source_count', 0)}`", f"- Converted Evidence: `{report.get('converted_evidence_count', 0)}`", f"- Converted Claims: `{report.get('converted_claim_count', 0)}`", f"- Qualified Claims: `{report.get('qualified_claim_count', 0)}`", f"- BOM Items: `{report.get('created_bom_item_count', 0)}`", f"- Material: `{report.get('material_name', 'unknown')}`", "", "## Stages", ""]
    lines.extend(f"- `{name}`: `{'passed' if value.get('passed') else 'failed'}` - {value.get('detail', '')}" for name, value in stages.items())
    lines.extend(["", "## Boundaries", "", "- No live search, live fetch, or network access is performed.", "- Every mutating stage is separately confirmed.", "- The generated view is not a source of truth.", ""])
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the isolated operator mock search-to-Evidence-BOM closure demo.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_operator_search_to_bom_demo(args.root)
    except (OperatorSearchToBomDemoError, OSError, ValueError) as error:
        print(json.dumps({"status": "failed", "passed": False, "blocking_issues": [_issue("runner", str(error))]}, indent=2))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

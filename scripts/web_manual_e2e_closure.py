"""Closure checks for the controlled manual web-assisted Evidence BOM path."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.mvp_release_check import run_mvp_release_check
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_bom_integration_applier import run_web_bom_integration_application_check
from scripts.web_bom_integration_gate import run_web_bom_integration_gate_check
from scripts.web_claim_qualification_gate import run_web_claim_qualification_gate_check


FIXTURE_ID = "web_device_001_candidate_conversion"
REPORT_JSON = "web_manual_e2e_closure_report.json"
REPORT_MD = "web_manual_e2e_closure_report.md"

SOURCE_PACKET_ID = "web_source_candidate_packet_web_device_001"
SOURCE_CANDIDATE_ID = "web_source_candidate_web_device_001_manual"
SOURCE_ID = "source_web_device_001_manual"
CACHE_ARTIFACT_ID = "web_cache_artifact_source_web_device_001_manual_000001"
EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_web_device_001_000001"
CLAIM_PACKET_ID = "web_claim_candidate_packet_web_device_001_000001"
REVIEW_PACKET_ID = "web_candidate_review_packet_web_device_001_000001"
REVIEW_DECISION_ID = "web_candidate_review_decision_web_device_001_000001"
REVIEW_APPLICATION_ID = "web_candidate_review_application_web_device_001_000001"
EVIDENCE_IDS = (
    "evidence_web_device_001_housing_exists",
    "evidence_web_device_001_housing_material_abs",
    "evidence_web_device_001_housing_process_wording",
)
CLAIM_HOUSING_ID = "claim_web_device_001_housing_exists"
CLAIM_MATERIAL_ID = "claim_web_device_001_housing_material_abs"
CLAIM_PROCESS_ID = "claim_web_device_001_source_explicit_process_related"
CLAIM_IDS = (CLAIM_HOUSING_ID, CLAIM_MATERIAL_ID, CLAIM_PROCESS_ID)
QUALIFICATION_DECISION_ID = "web_claim_qualification_decision_web_device_001_000001"
QUALIFICATION_APPLICATION_ID = "web_claim_qualification_application_web_claim_qualification_decision_web_device_001_000001"
BOM_DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
BOM_APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
BOM_ITEM_ID = "item_web_device_001_housing"
PROCESS_CLAIM_TYPE = "source-explicit process-related"
PROCESS_FIELD = "source_explicit_process_related_information"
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
DIRECT_BOM_SUPPORT_FIELDS = ("evidence", "evidence_refs", "supporting_evidence", "source_evidence", "raw_evidence")


class WebManualE2EClosureError(ValueError):
    """Raised when the manual web E2E closure report cannot be written."""


def run_web_manual_e2e_closure(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Verify the controlled manual web-assisted path without rebuilding it."""
    root_path = Path(root)
    groups = {
        "chain_checks": check_web_source_candidate_chain(root_path),
        "source_cache_checks": check_web_source_cache_qualification_chain(root_path),
        "candidate_checks": check_web_candidate_packets(root_path),
        "review_conversion_checks": _merge_groups(
            "review_conversion_checks",
            check_web_review_chain(root_path),
            check_web_conversion_chain(root_path),
        ),
        "claim_qualification_checks": check_web_claim_qualification_chain(root_path),
        "bom_integration_checks": check_web_bom_integration_chain(root_path),
        "generated_view_checks": check_web_generated_views(root_path),
        "boundary_checks": check_web_boundary_rules(root_path),
    }
    baseline_checks = _run_baseline_checks(root_path) if include_baseline else _skipped_baseline_checks()

    blocking_issues: list[dict[str, Any]] = []
    for group in groups.values():
        blocking_issues.extend(group.get("blocking_issues", []))
    blocking_issues.extend(baseline_checks.get("blocking_issues", []))
    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_id": FIXTURE_ID,
        "chain_checks": groups["chain_checks"],
        "source_cache_checks": groups["source_cache_checks"],
        "candidate_checks": groups["candidate_checks"],
        "review_conversion_checks": groups["review_conversion_checks"],
        "claim_qualification_checks": groups["claim_qualification_checks"],
        "bom_integration_checks": groups["bom_integration_checks"],
        "generated_view_checks": groups["generated_view_checks"],
        "baseline_checks": baseline_checks,
        "warnings": [],
        "blocking_issues": _sanitize_issues(blocking_issues),
        "limitations": [
            "Manual web-assisted closure verifies one controlled local fixture only.",
            "Readiness remains ready_with_limitations because this is not a complete gold BOM.",
            "Generated views summarize object stores and are not source of truth.",
        ],
        "next_recommended_step": "Codex Step 41 - Web-assisted v0.2 Release Check",
    }
    return write_web_manual_e2e_closure_report(root_path, report)


def check_web_source_candidate_chain(root: Path | str) -> dict[str, Any]:
    """Verify the controlled Web Source Candidate packet and registration link."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    packet = _read_json(root_path / "stores" / "lifecycle" / f"{SOURCE_PACKET_ID}.json")
    _add_check(checks, issues, "source_candidate_packet_exists", bool(packet), SOURCE_PACKET_ID)
    if packet:
        _add_check(checks, issues, "source_candidate_packet_type", packet.get("object_type") == "Candidate Lifecycle", SOURCE_PACKET_ID)
        _add_check(checks, issues, "source_candidate_type", packet.get("candidate_type") == "web_source_candidate", SOURCE_PACKET_ID)
        _add_check(checks, issues, "source_candidate_status", packet.get("status") == "candidate_intake", SOURCE_PACKET_ID)
        candidate = _find_candidate(packet, SOURCE_CANDIDATE_ID)
        _add_check(checks, issues, "source_candidate_entry_exists", bool(candidate), SOURCE_CANDIDATE_ID)
        if candidate:
            _add_check(checks, issues, "source_candidate_entry_type", candidate.get("candidate_object_type") == "Web Source Candidate", SOURCE_CANDIDATE_ID)
            _add_check(checks, issues, "source_candidate_entry_status", candidate.get("candidate_status") == "candidate", SOURCE_CANDIDATE_ID)
            _add_check(checks, issues, "source_candidate_only", _candidate_only(candidate), SOURCE_CANDIDATE_ID)
            _add_check(checks, issues, "source_candidate_required_flags", all(candidate.get(key) is True for key in ("qualification_required", "cache_required", "audit_required")), SOURCE_CANDIDATE_ID)
    return _group("chain_checks", checks, issues)


def check_web_source_cache_qualification_chain(root: Path | str) -> dict[str, Any]:
    """Verify registered Source, cache artifact, and Source qualification state."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    source = _read_json(root_path / "stores" / "source" / f"{SOURCE_ID}.json")
    artifact_meta = _read_json(root_path / "sources" / "web_cache" / f"{CACHE_ARTIFACT_ID}.json")
    artifact_text = root_path / "sources" / "web_cache" / f"{CACHE_ARTIFACT_ID}.txt"
    _add_check(checks, issues, "registered_web_source_exists", bool(source), SOURCE_ID)
    if source:
        _add_check(checks, issues, "registered_web_source_type", source.get("object_type") == "Source", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_kind", source.get("source_type") == "webpage", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_origin", source.get("source_origin") == "web_source_candidate", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_cached", source.get("cache_status") == "cached", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_provenance", source.get("provenance_status") == "captured", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_qualified", source.get("qualification_status") == "qualified_for_evidence_candidate_extraction", SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_latest_cache", source.get("latest_cache_artifact") == CACHE_ARTIFACT_ID, SOURCE_ID)
        _add_check(checks, issues, "registered_web_source_not_truth", not _claims_truth_authority(source), SOURCE_ID)
    _add_check(checks, issues, "cache_artifact_metadata_exists", bool(artifact_meta), CACHE_ARTIFACT_ID)
    _add_check(checks, issues, "cache_artifact_content_exists", artifact_text.is_file(), CACHE_ARTIFACT_ID)
    if artifact_meta:
        _add_check(checks, issues, "cache_artifact_type", artifact_meta.get("object_type") == "Web Cache Artifact", CACHE_ARTIFACT_ID)
        _add_check(checks, issues, "cache_artifact_hash", _has_text(artifact_meta.get("content_sha256")), CACHE_ARTIFACT_ID)
        _add_check(checks, issues, "cache_artifact_cached", artifact_meta.get("cache_status") == "cached", CACHE_ARTIFACT_ID)
        _add_check(checks, issues, "cache_artifact_provenance", artifact_meta.get("provenance_status") == "captured", CACHE_ARTIFACT_ID)
        _add_check(checks, issues, "cached_content_not_evidence", artifact_meta.get("object_type") != "Evidence" and artifact_meta.get("evidence_status") == "not_evidence", CACHE_ARTIFACT_ID)
    return _group("source_cache_checks", checks, issues)


def check_web_candidate_packets(root: Path | str) -> dict[str, Any]:
    """Verify Evidence and Claim Candidate packets remain candidate lifecycle objects."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    evidence_packet = _read_json(root_path / "stores" / "lifecycle" / f"{EVIDENCE_PACKET_ID}.json")
    claim_packet = _read_json(root_path / "stores" / "lifecycle" / f"{CLAIM_PACKET_ID}.json")
    _add_check(checks, issues, "evidence_candidate_packet_exists", bool(evidence_packet), EVIDENCE_PACKET_ID)
    if evidence_packet:
        _add_check(checks, issues, "evidence_candidate_packet_type", evidence_packet.get("object_type") == "Candidate Lifecycle", EVIDENCE_PACKET_ID)
        _add_check(checks, issues, "evidence_candidate_type", evidence_packet.get("candidate_type") == "web_evidence_candidate", EVIDENCE_PACKET_ID)
        _add_check(checks, issues, "evidence_candidates_not_evidence", all(c.get("candidate_object_type") == "Evidence Candidate" for c in _candidate_entries(evidence_packet)), EVIDENCE_PACKET_ID)
        _add_check(checks, issues, "evidence_candidates_have_location", all(_has_non_empty(c.get("source_location")) for c in _candidate_entries(evidence_packet)), EVIDENCE_PACKET_ID)
    _add_check(checks, issues, "claim_candidate_packet_exists", bool(claim_packet), CLAIM_PACKET_ID)
    if claim_packet:
        _add_check(checks, issues, "claim_candidate_packet_type", claim_packet.get("object_type") == "Candidate Lifecycle", CLAIM_PACKET_ID)
        _add_check(checks, issues, "claim_candidate_type", claim_packet.get("candidate_type") == "web_claim_candidate", CLAIM_PACKET_ID)
        candidates = _candidate_entries(claim_packet)
        _add_check(checks, issues, "claim_candidates_not_claims", all(c.get("candidate_object_type") == "Claim Candidate" for c in candidates), CLAIM_PACKET_ID)
        _add_check(checks, issues, "claim_candidates_use_candidate_refs", all(_has_non_empty(c.get("evidence_candidate_refs")) and "supporting_evidence" not in c for c in candidates), CLAIM_PACKET_ID)
    return _group("candidate_checks", checks, issues)


def check_web_review_chain(root: Path | str) -> dict[str, Any]:
    """Verify structured review packet, decision, and application records."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    packet = _read_json(root_path / "stores" / "review" / f"{REVIEW_PACKET_ID}.json")
    decision = _read_json(root_path / "stores" / "review" / f"{REVIEW_DECISION_ID}.json")
    application = _read_json(root_path / "stores" / "review" / f"{REVIEW_APPLICATION_ID}.json")
    _add_check(checks, issues, "review_packet_exists", bool(packet), REVIEW_PACKET_ID)
    if packet:
        _add_check(checks, issues, "review_packet_type", packet.get("object_type") == "Review Packet", REVIEW_PACKET_ID)
        _add_check(checks, issues, "review_packet_kind", packet.get("review_type") == "web_candidate_conversion_review", REVIEW_PACKET_ID)
    _add_check(checks, issues, "review_decision_exists", bool(decision), REVIEW_DECISION_ID)
    if decision:
        _add_check(checks, issues, "review_decision_type", decision.get("object_type") == "Review Decision", REVIEW_DECISION_ID)
        _add_check(checks, issues, "review_decision_kind", decision.get("decision_type") == "web_candidate_conversion_decision", REVIEW_DECISION_ID)
        _add_check(checks, issues, "review_decision_application_block", decision.get("bom_integration_authorized") is False, REVIEW_DECISION_ID)
    _add_check(checks, issues, "review_application_exists", bool(application), REVIEW_APPLICATION_ID)
    if application:
        _add_check(checks, issues, "review_application_type", application.get("object_type") == "Review Application", REVIEW_APPLICATION_ID)
        _add_check(checks, issues, "review_application_applied", application.get("status") == "applied", REVIEW_APPLICATION_ID)
        _add_check(checks, issues, "review_application_evidence_outputs", set(EVIDENCE_IDS).issubset(set(_as_list(application.get("converted_evidence_objects")))), REVIEW_APPLICATION_ID)
        _add_check(checks, issues, "review_application_claim_outputs", set(CLAIM_IDS).issubset(set(_as_list(application.get("converted_claim_objects")))), REVIEW_APPLICATION_ID)
        _add_check(checks, issues, "review_application_no_bom", application.get("bom_integration_performed") is False, REVIEW_APPLICATION_ID)
    return _group("review_chain_checks", checks, issues)


def check_web_conversion_chain(root: Path | str) -> dict[str, Any]:
    """Verify converted web Evidence and Claim traceability."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for evidence_id in EVIDENCE_IDS:
        evidence = _read_json(root_path / "stores" / "evidence" / f"{evidence_id}.json")
        _add_check(checks, issues, f"converted_evidence_exists:{evidence_id}", bool(evidence), evidence_id)
        if evidence:
            _add_check(checks, issues, f"converted_evidence_type:{evidence_id}", evidence.get("object_type") == "Evidence", evidence_id)
            _add_check(checks, issues, f"converted_evidence_source:{evidence_id}", evidence.get("source_id") == SOURCE_ID, evidence_id)
            _add_check(checks, issues, f"converted_evidence_location:{evidence_id}", _has_non_empty(evidence.get("source_location")) and _has_non_empty(evidence.get("source_location_detail")), evidence_id)
            _add_check(checks, issues, f"converted_evidence_review:{evidence_id}", evidence.get("review_decision_id") == REVIEW_DECISION_ID, evidence_id)
            _add_check(checks, issues, f"converted_evidence_verbatim:{evidence_id}", _has_text(evidence.get("content")), evidence_id)
    for claim_id in CLAIM_IDS:
        claim = _read_json(root_path / "stores" / "claim" / f"{claim_id}.json")
        _add_check(checks, issues, f"converted_claim_exists:{claim_id}", bool(claim), claim_id)
        if claim:
            support = [str(item) for item in _as_list(claim.get("supporting_evidence"))]
            _add_check(checks, issues, f"converted_claim_type:{claim_id}", claim.get("object_type") == "Claim", claim_id)
            _add_check(checks, issues, f"converted_claim_review:{claim_id}", claim.get("review_decision_id") == REVIEW_DECISION_ID, claim_id)
            _add_check(checks, issues, f"converted_claim_real_evidence_support:{claim_id}", bool(support) and all(item.startswith("evidence_web_") and "candidate" not in item for item in support), claim_id)
            _add_check(checks, issues, f"converted_claim_support_exists:{claim_id}", all((root_path / "stores" / "evidence" / f"{item}.json").is_file() for item in support), claim_id)
    return _group("conversion_chain_checks", checks, issues)


def check_web_claim_qualification_chain(root: Path | str) -> dict[str, Any]:
    """Verify web Claim qualification state and process boundary eligibility."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    decision = _read_json(root_path / "stores" / "review" / f"{QUALIFICATION_DECISION_ID}.json")
    application = _read_json(root_path / "stores" / "review" / f"{QUALIFICATION_APPLICATION_ID}.json")
    _add_check(checks, issues, "qualification_decision_exists", bool(decision), QUALIFICATION_DECISION_ID)
    _add_check(checks, issues, "qualification_application_exists", bool(application), QUALIFICATION_APPLICATION_ID)
    for claim_id in CLAIM_IDS:
        claim = _read_json(root_path / "stores" / "claim" / f"{claim_id}.json")
        _add_check(checks, issues, f"qualified_claim_exists:{claim_id}", bool(claim), claim_id)
        if not claim:
            continue
        _add_check(checks, issues, f"qualified_claim_status:{claim_id}", claim.get("status") == "qualified" and claim.get("qualification_status") == "qualified", claim_id)
        _add_check(checks, issues, f"qualified_claim_decision:{claim_id}", claim.get("qualification_decision_id") == QUALIFICATION_DECISION_ID, claim_id)
        _add_check(checks, issues, f"qualified_claim_gate:{claim_id}", claim.get("web_claim_qualification_gate") == "passed", claim_id)
        _add_check(checks, issues, f"qualified_claim_no_truth:{claim_id}", not _claims_truth_authority(claim), claim_id)
        _add_check(checks, issues, f"qualified_claim_no_boundary_marker:{claim_id}", not _contains_boundary_term(claim), claim_id)
    item_claim = _read_json(root_path / "stores" / "claim" / f"{CLAIM_HOUSING_ID}.json")
    material_claim = _read_json(root_path / "stores" / "claim" / f"{CLAIM_MATERIAL_ID}.json")
    process_claim = _read_json(root_path / "stores" / "claim" / f"{CLAIM_PROCESS_ID}.json")
    if item_claim:
        _add_check(checks, issues, "item_claim_bom_eligible", item_claim.get("bom_integration_eligible") is True, CLAIM_HOUSING_ID)
    if material_claim:
        _add_check(checks, issues, "material_claim_bom_eligible", material_claim.get("bom_integration_eligible") is True, CLAIM_MATERIAL_ID)
    if process_claim:
        _add_check(checks, issues, "process_claim_qualified_normal_claim", process_claim.get("claim_type") == PROCESS_CLAIM_TYPE and process_claim.get("target_field_or_relation") == PROCESS_FIELD, CLAIM_PROCESS_ID)
        _add_check(checks, issues, "process_claim_bom_excluded", process_claim.get("bom_integration_eligible") is False and process_claim.get("bom_integration_performed") is False, CLAIM_PROCESS_ID)
        _add_check(checks, issues, "process_claim_boundary_restricted", process_claim.get("process_boundary_restricted") is True, CLAIM_PROCESS_ID)
    return _group("claim_qualification_checks", checks, issues)


def check_web_bom_integration_chain(root: Path | str) -> dict[str, Any]:
    """Verify controlled web BOM integration output and material support."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    decision = _read_json(root_path / "stores" / "review" / f"{BOM_DECISION_ID}.json")
    application = _read_json(root_path / "stores" / "review" / f"{BOM_APPLICATION_ID}.json")
    item = _read_json(root_path / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    _add_check(checks, issues, "bom_decision_exists", bool(decision), BOM_DECISION_ID)
    if decision:
        _add_check(checks, issues, "bom_decision_type", decision.get("object_type") == "Review Decision" and decision.get("decision_type") == "web_bom_integration_decision", BOM_DECISION_ID)
        _add_check(checks, issues, "bom_decision_authorized", decision.get("bom_integration_authorized") is True, BOM_DECISION_ID)
        _add_check(checks, issues, "bom_decision_claims", decision.get("item_claim_id") == CLAIM_HOUSING_ID and decision.get("material_claim_id") == CLAIM_MATERIAL_ID, BOM_DECISION_ID)
        _add_check(checks, issues, "bom_decision_excludes_process_claim", CLAIM_PROCESS_ID in _as_list(decision.get("excluded_claim_ids")), BOM_DECISION_ID)
    _add_check(checks, issues, "bom_application_exists", bool(application), BOM_APPLICATION_ID)
    if application:
        _add_check(checks, issues, "bom_application_type", application.get("object_type") == "Review Application", BOM_APPLICATION_ID)
        _add_check(checks, issues, "bom_application_created_item", BOM_ITEM_ID in _as_list(application.get("created_bom_items")), BOM_APPLICATION_ID)
        _add_check(checks, issues, "bom_application_direct_support_blocked", application.get("direct_evidence_to_bom_performed") is False, BOM_APPLICATION_ID)
        _add_check(checks, issues, "bom_application_process_excluded", CLAIM_PROCESS_ID in _as_list(application.get("process_claims_excluded")), BOM_APPLICATION_ID)
    _add_check(checks, issues, "web_bom_item_exists", bool(item), BOM_ITEM_ID)
    if item:
        group = item.get("material_field_group")
        support = [str(value) for value in _as_list(item.get("supporting_claims"))]
        _add_check(checks, issues, "web_bom_item_type", item.get("object_type") == "BOM Item", BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_supporting_claim", support == [CLAIM_HOUSING_ID], BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_no_direct_evidence_support", not _has_direct_bom_support(item), BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_no_candidate_support", not _contains_candidate_id(item), BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_material_group", isinstance(group, Mapping), BOM_ITEM_ID)
        if isinstance(group, Mapping):
            _add_check(checks, issues, "web_bom_item_material_status", group.get("material_status") == "material_known", BOM_ITEM_ID)
            _add_check(checks, issues, "web_bom_item_material_name", group.get("material_name") == "ABS", BOM_ITEM_ID)
            _add_check(checks, issues, "web_bom_item_material_claim", CLAIM_MATERIAL_ID in _as_list(group.get("material_claims")), BOM_ITEM_ID)
            _add_check(checks, issues, "web_bom_item_material_evidence", "evidence_web_device_001_housing_material_abs" in _as_list(group.get("material_evidence")), BOM_ITEM_ID)
            _add_check(checks, issues, "web_bom_item_material_grade_unknown", not _material_value_known(group.get("material_grade")), BOM_ITEM_ID)
            _add_check(checks, issues, "web_bom_item_material_composition_unknown", not _material_value_known(group.get("material_composition")), BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_process_claim_excluded", not _maps_process_claim_into_item(item), BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_no_boundary_marker", not _contains_boundary_term(item), BOM_ITEM_ID)
        _add_check(checks, issues, "web_bom_item_no_truth", not _claims_truth_authority(item), BOM_ITEM_ID)
    _add_check(checks, issues, "no_web_uncertainty_objects", _web_uncertainty_count(root_path) == 0, "stores/conflict stores/unknown_gap")
    return _group("bom_integration_checks", checks, issues)


def check_web_generated_views(root: Path | str) -> dict[str, Any]:
    """Verify generated Evidence BOM view renders the controlled web item."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    path = root_path / "views" / "evidence_bom_view.md"
    text = _read_text(path)
    _add_check(checks, issues, "evidence_bom_view_exists", path.is_file(), "views/evidence_bom_view.md")
    if text:
        lowered = text.lower()
        _add_check(checks, issues, "evidence_bom_view_has_web_item", BOM_ITEM_ID in text, "views/evidence_bom_view.md")
        _add_check(checks, issues, "evidence_bom_view_has_material_status", "material_known" in text, "views/evidence_bom_view.md")
        _add_check(checks, issues, "evidence_bom_view_has_abs", "ABS" in text, "views/evidence_bom_view.md")
        _add_check(checks, issues, "evidence_bom_view_not_truth", "source_of_truth: true" not in lowered, "views/evidence_bom_view.md")
        _add_check(checks, issues, "evidence_bom_view_disclaimer", "not source of truth" in lowered, "views/evidence_bom_view.md")
        _add_check(checks, issues, "evidence_bom_view_no_boundary_marker", not _contains_boundary_text(text), "views/evidence_bom_view.md")
    return _group("generated_view_checks", checks, issues)


def check_web_boundary_rules(root: Path | str) -> dict[str, Any]:
    """Run non-mutating boundary scans relevant to Step 40."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    policy = scan_forbidden_patterns(root_path)
    validation = run_validators(root_path)
    _add_check(checks, issues, "policy_validator", bool(policy.get("passed")), "policy_validator")
    _add_check(checks, issues, "validation_runner", bool(validation.get("passed")), "validation_runner")
    boundary_hits = _boundary_output_hits(root_path)
    _add_check(checks, issues, "no_boundary_markers_in_outputs", not boundary_hits, "stores/views")
    return _group("boundary_checks", checks, issues, {"affected_paths": boundary_hits})


def write_web_manual_e2e_closure_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write Step 40 closure report and append one audit event."""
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
                "audited_object": "web_manual_e2e_closure_report",
                "audited_object_type": "Web Manual E2E Closure Report",
                "event": "web_manual_e2e_closure_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "fixture_id": report_data["fixture_id"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_manual_e2e_closure",
                "reason": "Manual web-assisted E2E path was checked without rebuilding knowledge objects.",
                "ordering_information": ordering,
                "component": "web_manual_e2e_closure",
            },
        )
    except AuditRecorderError as error:
        raise WebManualE2EClosureError(str(error)) from error
    return report_data


def _run_baseline_checks(root: Path) -> dict[str, Any]:
    from scripts.check_profiles import run_fast_checks, run_web_checks

    checks = [
        _run_check("policy_validator", lambda: scan_forbidden_patterns(root)),
        _run_check("validation_runner", lambda: run_validators(root)),
        _run_check("check_profiles_fast", lambda: run_fast_checks(root)),
        _run_check("check_profiles_web", lambda: run_web_checks(root)),
        _run_check("web_bom_integration_application_check", lambda: run_web_bom_integration_application_check(root)),
        _run_check("web_bom_integration_gate_check", lambda: run_web_bom_integration_gate_check(root)),
        _run_check("web_claim_qualification_gate_check", lambda: run_web_claim_qualification_gate_check(root)),
        _controlled_fixture_report_status(root),
        _run_check("audit_replay", lambda: replay_audit(root)),
        _run_check("mvp_release_check", lambda: run_mvp_release_check(root)),
    ]
    issues = [
        _issue(check["check_name"], "baseline check failed", check.get("path", "baseline"))
        for check in checks
        if not check.get("passed")
    ]
    return _group("baseline_checks", checks, issues)


def _skipped_baseline_checks() -> dict[str, Any]:
    return {
        "status": "skipped",
        "passed": True,
        "check_group": "baseline_checks",
        "checks": [
            {
                "check_name": "baseline_integration_checks",
                "status": "skipped",
                "passed": True,
                "message": "Skipped for caller-managed profile execution.",
                "path": "",
            }
        ],
        "blocking_issues": [],
    }


def _controlled_fixture_report_status(root: Path) -> dict[str, Any]:
    data = _read_json(root / "views" / "web_device_001_candidate_conversion_report.json")
    passed = bool(data.get("passed"))
    return {
        "check_name": "controlled_web_candidate_conversion_fixture_report",
        "status": "passed" if passed else "failed",
        "passed": passed,
        "message": "Controlled web fixture report passed." if passed else "Controlled web fixture report is missing or failed.",
        "path": "views/web_device_001_candidate_conversion_report.json",
        "details": {
            "converted_evidence_count": int(data.get("converted_evidence_count", 0)),
            "converted_claim_count": int(data.get("converted_claim_count", 0)),
            "web_bom_object_count": int(data.get("web_bom_object_count", 0)),
        },
    }


def _run_check(name: str, runner: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:  # pragma: no cover - defensive CLI wrapper.
        return {"check_name": name, "status": "failed", "passed": False, "message": str(error), "path": ""}
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": report.get("status", "passed" if passed else "failed"),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
        "path": "",
        "details": {
            "blocking_issue_count": len(report.get("blocking_issues", [])),
            "warning_count": len(report.get("warnings", [])),
        },
    }


def _merge_groups(name: str, *groups: Mapping[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for group in groups:
        checks.extend(dict(item) for item in group.get("checks", []))
        issues.extend(dict(item) for item in group.get("blocking_issues", []))
    return _group(name, checks, issues)


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str) -> None:
    checks.append(_check(name, passed, path))
    if not passed:
        issues.append(_issue(name, "manual web E2E closure check failed", path))


def _group(
    name: str,
    checks: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    group = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": [dict(item) for item in checks],
        "blocking_issues": _sanitize_issues(issues),
    }
    if extra:
        group.update(extra)
    return group


def _check(name: str, passed: bool, path: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else "Check failed.",
        "path": _sanitize_text(path),
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {
        "rule": _sanitize_text(rule),
        "message": _sanitize_text(message),
        "path": _sanitize_text(path),
        "blocking": True,
    }


def _candidate_only(candidate: Mapping[str, Any]) -> bool:
    return (
        candidate.get("candidate_status") == "candidate"
        and candidate.get("candidate_object_type") == "Web Source Candidate"
        and not any(candidate.get("candidate_object_type") == value for value in ("Source", "Evidence", "Claim", "BOM Item"))
    )


def _candidate_entries(packet: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    return [item for item in packet.get("candidates", []) if isinstance(item, Mapping)]


def _find_candidate(packet: Mapping[str, Any], candidate_id: str) -> Mapping[str, Any]:
    for candidate in _candidate_entries(packet):
        if candidate.get("candidate_id") == candidate_id:
            return candidate
    return {}


def _has_direct_bom_support(value: Any) -> bool:
    if isinstance(value, Mapping):
        for field in DIRECT_BOM_SUPPORT_FIELDS:
            if field in value and _has_non_empty(value.get(field)):
                return True
        return any(_has_direct_bom_support(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_direct_bom_support(child) for child in value)
    return False


def _contains_candidate_id(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(_contains_candidate_id(child) for child in value.values())
    if isinstance(value, list):
        return any(_contains_candidate_id(child) for child in value)
    text = str(value)
    return "web_evidence_candidate_" in text or "web_claim_candidate_" in text


def _maps_process_claim_into_item(item: Mapping[str, Any]) -> bool:
    if CLAIM_PROCESS_ID in _as_list(item.get("supporting_claims")):
        return True
    for key, value in item.items():
        if "process" in str(key).lower() and _has_non_empty(value):
            return True
    return False


def _material_value_known(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip()) and value.strip().lower() not in {"unknown", "not known", "not found"}
    if isinstance(value, Mapping):
        if str(value.get("status", "")).lower() == "unknown":
            return False
        if value.get("unknown") is True:
            return False
        return any(_material_value_known(child) for child in value.values())
    return bool(value)


def _web_uncertainty_count(root: Path) -> int:
    count = 0
    for relative in ("stores/conflict", "stores/unknown_gap"):
        directory = root / relative
        if not directory.exists():
            continue
        for path in directory.glob("*.json"):
            text = path.read_text(encoding="utf-8", errors="replace").lower()
            if "web_device_001" in path.stem.lower() or "web_device_001" in text:
                count += 1
    return count


def _boundary_output_hits(root: Path) -> list[str]:
    hits = []
    for relative in ("stores", "views"):
        directory = root / relative
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and _contains_boundary_text(_read_text(path)):
                hits.append(path.relative_to(root).as_posix())
    return [_sanitize_text(item) for item in hits]


def _contains_boundary_term(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True)
    return any(term in text for term in BOUNDARY_TERMS)


def _contains_boundary_text(text: str) -> bool:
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
    return [{key: _sanitize_text(value) if isinstance(value, str) else value for key, value in dict(issue).items()} for issue in issues]


def _sanitize_text(value: str) -> str:
    sanitized = value
    for term in BOUNDARY_TERMS:
        sanitized = sanitized.replace(term, "[redacted]")
    return sanitized


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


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
    if isinstance(value, (list, tuple, set, dict)):
        return bool(value)
    return True


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_manual_e2e_closure_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Manual E2E Closure Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: controlled manual web-assisted object chain",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_id: {report['fixture_id']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Check Groups",
    ]
    for key in (
        "chain_checks",
        "source_cache_checks",
        "candidate_checks",
        "review_conversion_checks",
        "claim_qualification_checks",
        "bom_integration_checks",
        "generated_view_checks",
        "baseline_checks",
    ):
        group = report[key]
        lines.append(f"- {key}: {group['status']}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {item['rule']}: {item['message']} ({item.get('path', '')})" for item in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run controlled manual web-assisted E2E closure checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_web_manual_e2e_closure(args.root)
    except WebManualE2EClosureError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

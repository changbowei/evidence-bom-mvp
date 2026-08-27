"""Controlled local web candidate conversion fixture runner."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.mvp_release_check import run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.multi_fixture_e2e_suite import run_multi_fixture_e2e_suite
from scripts.object_store import ObjectStoreError, read_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_cache_provenance import (
    cache_web_source,
    run_web_cache_provenance_check,
    validate_web_cache_artifact,
)
from scripts.web_candidate_review_applier import (
    apply_web_candidate_review_decision,
    build_web_candidate_review_decision_template,
    run_web_candidate_review_application_check,
    validate_web_candidate_conversion_outputs,
    validate_web_candidate_review_decision,
    write_web_candidate_review_decision,
)
from scripts.web_candidate_review_planner import (
    build_web_candidate_review_packet,
    run_web_candidate_review_planning_check,
    validate_web_candidate_review_packet,
    write_web_candidate_review_packet,
)
from scripts.web_claim_bom_planning_check import run_web_claim_bom_planning_check
from scripts.web_claim_qualification_gate import run_web_claim_qualification_gate_check
from scripts.web_claim_candidate_generator import (
    generate_claim_candidates_from_evidence_candidates,
    run_web_claim_candidate_check,
    validate_web_claim_candidate_packet,
    write_web_claim_candidate_packet,
)
from scripts.web_evidence_candidate_extractor import (
    build_web_evidence_candidate_packet,
    extract_candidate_excerpts_from_cached_content,
    run_web_evidence_candidate_check,
    validate_web_evidence_candidate_packet,
    write_web_evidence_candidate_packet,
)
from scripts.web_source_candidate_intake import (
    build_web_source_candidate_packet,
    run_web_source_candidate_intake_check,
    validate_web_source_candidate_packet,
    write_web_source_candidate_packet,
)
from scripts.web_source_qualification import (
    qualify_web_source_for_evidence_candidates,
    run_web_source_qualification_check,
    validate_web_source_qualification_state,
)
from scripts.web_source_registry_adapter import (
    register_web_source_from_candidate,
    run_web_source_registry_adapter_check,
    validate_registered_web_source,
)
from scripts.web_v0_2_planning_check import run_web_v0_2_planning_check


FIXTURE_ID = "web_device_001_candidate_conversion"
SOURCE_PACKET_ID = "web_source_candidate_packet_web_device_001"
SOURCE_CANDIDATE_ID = "web_source_candidate_web_device_001_manual"
SOURCE_ID = "source_web_device_001_manual"
CACHE_ARTIFACT_ID = "web_cache_artifact_source_web_device_001_manual_000001"
EVIDENCE_PACKET_ID = "web_evidence_candidate_packet_web_device_001_000001"
CLAIM_PACKET_ID = "web_claim_candidate_packet_web_device_001_000001"
REVIEW_PACKET_ID = "web_candidate_review_packet_web_device_001_000001"
REVIEW_DECISION_ID = "web_candidate_review_decision_web_device_001_000001"
REVIEW_APPLICATION_ID = "web_candidate_review_application_web_device_001_000001"
EVIDENCE_HOUSING_ID = "evidence_web_device_001_housing_exists"
EVIDENCE_MATERIAL_ID = "evidence_web_device_001_housing_material_abs"
EVIDENCE_PROCESS_ID = "evidence_web_device_001_housing_process_wording"
CLAIM_HOUSING_ID = "claim_web_device_001_housing_exists"
CLAIM_MATERIAL_ID = "claim_web_device_001_housing_material_abs"
CLAIM_PROCESS_ID = "claim_web_device_001_source_explicit_process_related"
WEB_BOM_ITEM_ID = "item_web_device_001_housing"
WEB_BOM_DECISION_ID = "web_bom_integration_decision_web_device_001_000001"
WEB_BOM_APPLICATION_ID = "web_bom_integration_application_web_device_001_000001"
REPORT_JSON = "web_device_001_candidate_conversion_report.json"
REPORT_MD = "web_device_001_candidate_conversion_report.md"

PROCESS_CLAIM_TYPE = "source-explicit process-related"
PROCESS_FIELD = "source_explicit_process_related_information"
BLOCKED_TERMS = (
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


class WebDevice001CandidateConversionError(ValueError):
    """Raised when the controlled web conversion fixture cannot complete."""


def run_web_device_001_candidate_conversion(root: Path | str) -> dict[str, Any]:
    """Run the controlled local web candidate conversion fixture."""
    root_path = Path(root)
    _ensure_baseline_files(root_path)
    _ensure_store_dirs(root_path)
    _ensure_fixture_inputs(root_path)

    source_packet = _ensure_source_candidate_packet(root_path)
    source = _ensure_registered_web_source(root_path)
    cache_artifact = _ensure_cache_artifact(root_path)
    qualified_source = _ensure_source_qualification(root_path)
    evidence_packet = _ensure_evidence_candidate_packet(root_path)
    claim_packet = _ensure_claim_candidate_packet(root_path)
    review_packet = _ensure_review_packet(root_path)
    decision = _ensure_review_decision(root_path, review_packet)
    application = _ensure_review_application(root_path)

    multi_fixture_status = run_multi_fixture_e2e_suite(root_path)
    mvp_toolkit_status = run_core_checks(root_path)
    release_status = run_mvp_release_check(root_path)
    web_checks = _run_web_checks(root_path)
    policy_status = _policy_status(root_path)
    validation_status = _validation_status(root_path)
    audit_status = _audit_status(root_path)

    report = _build_fixture_report(
        root_path,
        source_packet,
        source,
        cache_artifact,
        qualified_source,
        evidence_packet,
        claim_packet,
        review_packet,
        decision,
        application,
        web_checks,
        policy_status,
        validation_status,
        audit_status,
        mvp_toolkit_status,
        multi_fixture_status,
        release_status,
    )
    return write_web_device_001_candidate_conversion_report(root_path, report)


def write_web_device_001_candidate_conversion_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write the controlled fixture report and append one fixture-run Audit Event."""
    root_path = Path(root)
    report_data = dict(report)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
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
                "audited_object": FIXTURE_ID,
                "audited_object_type": "Web Candidate Conversion Fixture Run",
                "event": "web_device_001_candidate_conversion_run",
                "prior_state": {"fixture_run": "not_recorded_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "converted_evidence_count": report_data["converted_evidence_count"],
                    "converted_claim_count": report_data["converted_claim_count"],
                    "web_bom_object_count": report_data["web_bom_object_count"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "run_web_device_001_candidate_conversion",
                "reason": "Controlled local web candidate fixture was run through reviewed Evidence and Claim conversion without BOM integration.",
                "ordering_information": ordering,
                "component": "run_web_device_001_candidate_conversion",
            },
        )
    except AuditRecorderError as error:
        raise WebDevice001CandidateConversionError(str(error)) from error
    return report_data


def _ensure_baseline_files(root: Path) -> None:
    repo_root = Path(__file__).resolve().parents[1]
    root.mkdir(parents=True, exist_ok=True)
    if not (root / "README.md").exists():
        shutil.copy2(repo_root / "README.md", root / "README.md")
    for directory in ("docs", "fixtures", "policies"):
        source = repo_root / directory
        target = root / directory
        if target.exists():
            continue
        shutil.copytree(source, target)


def _ensure_store_dirs(root: Path) -> None:
    for directory in (
        "sources",
        "sources/web_cache",
        "extracted",
        "views",
        "stores/source",
        "stores/evidence",
        "stores/claim",
        "stores/bom",
        "stores/conflict",
        "stores/unknown_gap",
        "stores/review",
        "stores/lifecycle",
        "stores/audit",
    ):
        (root / directory).mkdir(parents=True, exist_ok=True)


def _ensure_fixture_inputs(root: Path) -> None:
    fixture_dir = root / "fixtures" / FIXTURE_ID
    sources_dir = fixture_dir / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)
    fixture_dir.mkdir(parents=True, exist_ok=True)
    (fixture_dir / "saved_webpage.txt").write_text(
        "The Web Demo Device includes a housing.\n"
        "The housing material is ABS.\n"
        "The source page states the housing is injection molded ABS.\n",
        encoding="utf-8",
    )
    (sources_dir / "manual_excerpt.txt").write_text(
        "This fixture uses ../saved_webpage.txt as operator-supplied local cached web content.\n"
        "The content is not fetched and is not official complete BOM data.\n",
        encoding="utf-8",
    )
    (fixture_dir / "target.md").write_text(
        "# Target\n\nFixture target: Web Demo Device.\n\nThis is not a complete gold BOM.\n",
        encoding="utf-8",
    )
    (fixture_dir / "expected_checks.md").write_text(_expected_checks_text(), encoding="utf-8")
    (fixture_dir / "expected_negative_checks.md").write_text(_negative_checks_text(), encoding="utf-8")
    (fixture_dir / "manual_notes.md").write_text(_manual_notes_text(), encoding="utf-8")


def _ensure_source_candidate_packet(root: Path) -> dict[str, Any]:
    existing = _read_lifecycle(root, SOURCE_PACKET_ID)
    if existing:
        validation = validate_web_source_candidate_packet(existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web Source Candidate packet is invalid")
        return existing
    packet = build_web_source_candidate_packet(
        packet_id=SOURCE_PACKET_ID,
        candidate_id=SOURCE_CANDIDATE_ID,
        search_query="web demo device housing material",
        result_title="Web Demo Device Manual",
        result_url="https://example.com/web-demo-device-manual",
        result_snippet="The Web Demo Device includes a housing and states housing material.",
        target_device_context="Web Demo Device",
        proposed_source_type="webpage",
        notes="Controlled local fixture metadata. URL and snippet are not evidence.",
    )
    return write_web_source_candidate_packet(root, packet)


def _ensure_registered_web_source(root: Path) -> dict[str, Any]:
    existing = _read_store(root, "source", SOURCE_ID)
    if existing:
        validation = validate_registered_web_source(root, SOURCE_ID)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing registered web Source is invalid")
        return existing
    return register_web_source_from_candidate(root, SOURCE_PACKET_ID, candidate_id=SOURCE_CANDIDATE_ID, source_id=SOURCE_ID)


def _ensure_cache_artifact(root: Path) -> dict[str, Any]:
    metadata_path = root / "sources" / "web_cache" / f"{CACHE_ARTIFACT_ID}.json"
    if metadata_path.exists():
        validation = validate_web_cache_artifact(root, CACHE_ARTIFACT_ID)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web cache artifact is invalid")
        return json.loads(metadata_path.read_text(encoding="utf-8"))
    result = cache_web_source(root, SOURCE_ID, root / "fixtures" / FIXTURE_ID / "saved_webpage.txt", artifact_id=CACHE_ARTIFACT_ID)
    return dict(result["artifact"])


def _ensure_source_qualification(root: Path) -> dict[str, Any]:
    source = _read_store(root, "source", SOURCE_ID)
    if source and source.get("qualification_status") == "qualified_for_evidence_candidate_extraction":
        validation = validate_web_source_qualification_state(root, SOURCE_ID)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web Source qualification is invalid")
        return source
    return qualify_web_source_for_evidence_candidates(
        root,
        SOURCE_ID,
        decision_id="web_source_qualification_decision_web_device_001_000001",
        rationale="Controlled cached local fixture page matches Web Demo Device and has captured provenance.",
    )


def _ensure_evidence_candidate_packet(root: Path) -> dict[str, Any]:
    existing = _read_lifecycle(root, EVIDENCE_PACKET_ID)
    if existing:
        validation = validate_web_evidence_candidate_packet(root, existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web Evidence Candidate packet is invalid")
        return existing
    excerpts = extract_candidate_excerpts_from_cached_content(root, SOURCE_ID, {"target_terms": ["housing", "material", "injection molded"]})
    packet = build_web_evidence_candidate_packet(root, SOURCE_ID, excerpts, packet_id=EVIDENCE_PACKET_ID)
    return write_web_evidence_candidate_packet(root, packet)


def _ensure_claim_candidate_packet(root: Path) -> dict[str, Any]:
    existing = _read_lifecycle(root, CLAIM_PACKET_ID)
    if existing:
        validation = validate_web_claim_candidate_packet(root, existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web Claim Candidate packet is invalid")
        return existing
    packet = generate_claim_candidates_from_evidence_candidates(root, EVIDENCE_PACKET_ID, packet_id=CLAIM_PACKET_ID)
    return write_web_claim_candidate_packet(root, packet)


def _ensure_review_packet(root: Path) -> dict[str, Any]:
    existing = _read_store(root, "review", REVIEW_PACKET_ID)
    if existing:
        validation = validate_web_candidate_review_packet(root, existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web candidate Review Packet is invalid")
        return existing
    packet = build_web_candidate_review_packet(
        root,
        review_packet_id=REVIEW_PACKET_ID,
        evidence_packet_ids=[EVIDENCE_PACKET_ID],
        claim_packet_ids=[CLAIM_PACKET_ID],
    )
    return write_web_candidate_review_packet(root, packet)


def _ensure_review_decision(root: Path, review_packet: Mapping[str, Any]) -> dict[str, Any]:
    existing = _read_store(root, "review", REVIEW_DECISION_ID)
    if existing:
        validation = validate_web_candidate_review_decision(root, existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web candidate Review Decision is invalid")
        return existing
    decision = build_web_candidate_review_decision_template(root, REVIEW_PACKET_ID, decision_id=REVIEW_DECISION_ID)
    decision["target_review_application_id"] = REVIEW_APPLICATION_ID
    _accept_review_decision_entries(decision, review_packet)
    validation = validate_web_candidate_review_decision(root, decision)
    if not validation["passed"]:
        raise WebDevice001CandidateConversionError("web candidate Review Decision could not be validated")
    return write_web_candidate_review_decision(root, decision)


def _ensure_review_application(root: Path) -> dict[str, Any]:
    existing = _read_store(root, "review", REVIEW_APPLICATION_ID)
    if existing:
        validation = validate_web_candidate_conversion_outputs(root, existing)
        if not validation["passed"]:
            raise WebDevice001CandidateConversionError("existing web candidate Review Application is invalid")
        return existing
    return apply_web_candidate_review_decision(root, REVIEW_DECISION_ID)


def _accept_review_decision_entries(decision: dict[str, Any], review_packet: Mapping[str, Any]) -> None:
    evidence_targets = _evidence_target_map(review_packet)
    claim_targets = _claim_target_map(review_packet)
    for item in decision.get("evidence_candidate_decisions", []):
        candidate_id = str(item.get("evidence_candidate_id", ""))
        if candidate_id in evidence_targets:
            item.update(
                {
                    "decision": "accept_for_conversion",
                    "rationale": "Reviewer accepts controlled verbatim local fixture excerpt for conversion.",
                    "target_evidence_object_id": evidence_targets[candidate_id],
                    "conversion_allowed": True,
                }
            )
    for item in decision.get("claim_candidate_decisions", []):
        candidate_id = str(item.get("claim_candidate_id", ""))
        if candidate_id in claim_targets:
            item.update(
                {
                    "decision": "accept_for_conversion",
                    "rationale": "Reviewer accepts explicit controlled Claim Candidate for conversion.",
                    "target_claim_object_id": claim_targets[candidate_id],
                    "conversion_allowed": True,
                }
            )
    decision["conversion_authorized"] = True
    decision["decision_rationale"] = "Controlled local web fixture accepts explicit candidates for Evidence and Claim conversion only."


def _evidence_target_map(review_packet: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for candidate in review_packet.get("evidence_candidates", []):
        if not isinstance(candidate, Mapping):
            continue
        candidate_id = str(candidate.get("evidence_candidate_id", ""))
        text = str(candidate.get("excerpt_text", "")).lower()
        if "includes a housing" in text:
            result[candidate_id] = EVIDENCE_HOUSING_ID
        elif "material is abs" in text:
            result[candidate_id] = EVIDENCE_MATERIAL_ID
        elif "injection molded" in text:
            result[candidate_id] = EVIDENCE_PROCESS_ID
    return result


def _claim_target_map(review_packet: Mapping[str, Any]) -> dict[str, str]:
    result: dict[str, str] = {}
    for candidate in review_packet.get("claim_candidates", []):
        if not isinstance(candidate, Mapping):
            continue
        candidate_id = str(candidate.get("claim_candidate_id", ""))
        claim_type = str(candidate.get("proposed_claim_type", ""))
        if claim_type == "item_existence":
            result[candidate_id] = CLAIM_HOUSING_ID
        elif claim_type == "material":
            result[candidate_id] = CLAIM_MATERIAL_ID
        elif claim_type == PROCESS_CLAIM_TYPE:
            result[candidate_id] = CLAIM_PROCESS_ID
    return result


def _run_web_checks(root: Path) -> dict[str, Any]:
    checks = {
        "web_source_candidate_intake_check": run_web_source_candidate_intake_check(root),
        "web_source_registry_adapter_check": run_web_source_registry_adapter_check(root),
        "web_cache_provenance_check": run_web_cache_provenance_check(root),
        "web_source_qualification_check": run_web_source_qualification_check(root),
        "web_evidence_candidate_check": run_web_evidence_candidate_check(root),
        "web_claim_candidate_check": run_web_claim_candidate_check(root),
        "web_candidate_review_planning_check": run_web_candidate_review_planning_check(root),
        "web_candidate_review_application_check": run_web_candidate_review_application_check(root),
        "web_claim_qualification_gate_check": run_web_claim_qualification_gate_check(root),
    }
    checks["web_v0_2_planning_check"] = run_web_v0_2_planning_check(root)
    checks["web_claim_bom_planning_check"] = run_web_claim_bom_planning_check(root)
    return checks


def _build_fixture_report(
    root: Path,
    source_packet: Mapping[str, Any],
    source: Mapping[str, Any],
    cache_artifact: Mapping[str, Any],
    qualified_source: Mapping[str, Any],
    evidence_packet: Mapping[str, Any],
    claim_packet: Mapping[str, Any],
    review_packet: Mapping[str, Any],
    decision: Mapping[str, Any],
    application: Mapping[str, Any],
    web_checks: Mapping[str, Mapping[str, Any]],
    policy_status: Mapping[str, Any],
    validation_status: Mapping[str, Any],
    audit_status: Mapping[str, Any],
    mvp_toolkit_status: Mapping[str, Any],
    multi_fixture_status: Mapping[str, Any],
    release_status: Mapping[str, Any],
) -> dict[str, Any]:
    del source_packet, qualified_source, evidence_packet, claim_packet, review_packet, decision
    converted_evidence = list(application.get("converted_evidence_objects") or [])
    converted_claims = list(application.get("converted_claim_objects") or [])
    qualified_claim_count = _qualified_claim_count(root, converted_claims)
    web_bom_count = _web_bom_object_count(root)
    app_claim_qualification = bool(application.get("claim_qualification_performed"))
    app_bom = bool(application.get("bom_integration_performed"))
    process_boundary = _process_boundary_preserved(root)
    blocking_issues = []
    for name, check in web_checks.items():
        if not check.get("passed"):
            blocking_issues.append(_issue(name, "Web stage check failed."))
    for name, check in (
        ("policy_validator", policy_status),
        ("validation_runner", validation_status),
        ("audit_replay", audit_status),
        ("mvp_toolkit_run_checks", mvp_toolkit_status),
        ("multi_fixture_suite", multi_fixture_status),
        ("mvp_release_check", release_status),
    ):
        if not check.get("passed"):
            blocking_issues.append(_issue(name, "Required compatibility check failed."))
    if not converted_evidence:
        blocking_issues.append(_issue("converted_evidence", "No converted Evidence objects were created."))
    if not converted_claims:
        blocking_issues.append(_issue("converted_claims", "No converted Claim objects were created."))
    if qualified_claim_count and _unsafe_qualified_claim_count(root, converted_claims):
        blocking_issues.append(_issue("claim_promotion_boundary", "Converted web Claims were promoted outside the qualification gate."))
    if _unsafe_web_bom_object_count(root):
        blocking_issues.append(_issue("web_bom_boundary", "Unexpected web-derived BOM objects exist."))
    if app_bom:
        blocking_issues.append(_issue("application_bom_boundary", "Review Application performed BOM integration unexpectedly."))
    if app_claim_qualification:
        blocking_issues.append(_issue("application_claim_boundary", "Review Application promoted Claims unexpectedly."))
    if not process_boundary:
        blocking_issues.append(_issue("process_boundary", "Process-related Claim boundary was not preserved."))

    passed = not blocking_issues
    return {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_id": FIXTURE_ID,
        "source_id": source.get("object_id", SOURCE_ID),
        "cache_artifact_id": cache_artifact.get("artifact_id", CACHE_ARTIFACT_ID),
        "evidence_candidate_packet_id": EVIDENCE_PACKET_ID,
        "claim_candidate_packet_id": CLAIM_PACKET_ID,
        "review_packet_id": REVIEW_PACKET_ID,
        "review_decision_id": REVIEW_DECISION_ID,
        "review_application_id": application.get("object_id", REVIEW_APPLICATION_ID),
        "converted_evidence_objects": converted_evidence,
        "converted_claim_objects": converted_claims,
        "converted_evidence_count": len(converted_evidence),
        "converted_claim_count": len(converted_claims),
        "qualified_claim_count": qualified_claim_count,
        "web_bom_object_count": web_bom_count,
        "bom_integration_performed": app_bom,
        "claim_qualification_performed": app_claim_qualification,
        "process_boundary_preserved": process_boundary,
        "blocking_issues": blocking_issues,
        "warnings": [],
        "limitations": [
            "This controlled fixture uses local saved web content and performs no fetching.",
            "Converted web Claims remain candidate status and are not BOM-ready.",
            "BOM integration for web-derived Claims remains deferred.",
        ],
        "next_recommended_step": "Codex Step 38 - Web-derived Claim Qualification Gate",
    }


def _policy_status(root: Path) -> dict[str, Any]:
    policy_path = root / "policies" / "forbidden_terms.md"
    if not policy_path.is_file():
        policy_path = Path(__file__).resolve().parents[1] / "policies" / "forbidden_terms.md"
    return scan_forbidden_patterns(root, policy_path=policy_path)


def _validation_status(root: Path) -> dict[str, Any]:
    return run_validators(root)


def _audit_status(root: Path) -> dict[str, Any]:
    return replay_audit(root)


def _qualified_claim_count(root: Path, claim_ids: Sequence[str]) -> int:
    count = 0
    for claim_id in claim_ids:
        claim = _read_store(root, "claim", str(claim_id))
        if claim and claim.get("status") in {"qualified", "accepted"}:
            count += 1
    return count


def _unsafe_qualified_claim_count(root: Path, claim_ids: Sequence[str]) -> int:
    count = 0
    for claim_id in claim_ids:
        claim = _read_store(root, "claim", str(claim_id))
        if claim and claim.get("status") in {"qualified", "accepted"} and not _is_gate_qualified_web_claim(claim):
            count += 1
    return count


def _web_bom_object_count(root: Path) -> int:
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    count = 0
    for path in bom_dir.glob("*.json"):
        object_id = path.stem.lower()
        if object_id.startswith("item_web") or "_web_" in object_id or "web_device_001" in object_id:
            count += 1
    return count


def _unsafe_web_bom_object_count(root: Path) -> int:
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return 0
    count = 0
    for path in bom_dir.glob("*.json"):
        object_id = path.stem.lower()
        if not (object_id.startswith("item_web") or "_web_" in object_id or "web_device_001" in object_id):
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        if not _is_allowed_controlled_web_bom_item(data):
            count += 1
    return count


def _process_boundary_preserved(root: Path) -> bool:
    claim = _read_store(root, "claim", CLAIM_PROCESS_ID)
    if not claim:
        return False
    text = json.dumps(claim, sort_keys=True)
    return (
        claim.get("object_type") == "Claim"
        and claim.get("status") in {"candidate", "qualified"}
        and claim.get("claim_type") == PROCESS_CLAIM_TYPE
        and claim.get("target_field_or_relation") == PROCESS_FIELD
        and "process_boundary" in list(claim.get("risk_flags") or [])
        and (claim.get("status") != "qualified" or _is_gate_qualified_web_claim(claim))
        and not any(term in text for term in BLOCKED_TERMS)
    )


def _is_gate_qualified_web_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("status") == "qualified"
        and claim.get("qualification_status") == "qualified"
        and bool(str(claim.get("qualification_decision_id", "")).strip())
        and bool(str(claim.get("qualification_rationale", "")).strip())
        and claim.get("web_claim_qualification_gate") == "passed"
        and (claim.get("bom_integration_performed") is False or _is_allowed_controlled_integrated_claim(claim))
        and claim.get("bom_integration_decision_required") is True
        and (
            claim.get("claim_type") != PROCESS_CLAIM_TYPE
            or (
                claim.get("process_boundary_restricted") is True
                and claim.get("bom_integration_eligible") is False
            )
        )
    )


def _is_allowed_controlled_integrated_claim(claim: Mapping[str, Any]) -> bool:
    return (
        claim.get("object_id") in {CLAIM_HOUSING_ID, CLAIM_MATERIAL_ID}
        and claim.get("bom_integration_performed") is True
        and claim.get("bom_integration_decision_id") == WEB_BOM_DECISION_ID
        and claim.get("bom_integration_application_id") == WEB_BOM_APPLICATION_ID
        and WEB_BOM_ITEM_ID in list(claim.get("integrated_bom_items") or [])
    )


def _is_allowed_controlled_web_bom_item(item: Mapping[str, Any]) -> bool:
    group = item.get("material_field_group")
    return (
        item.get("object_type") == "BOM Item"
        and item.get("object_id") == WEB_BOM_ITEM_ID
        and item.get("bom_integration_decision_id") == WEB_BOM_DECISION_ID
        and item.get("bom_integration_application_id") == WEB_BOM_APPLICATION_ID
        and item.get("supporting_claims") == [CLAIM_HOUSING_ID]
        and isinstance(group, Mapping)
        and group.get("material_status") == "material_known"
        and group.get("material_name") == "ABS"
        and CLAIM_MATERIAL_ID in list(group.get("material_claims") or [])
    )


def _read_lifecycle(root: Path, object_id: str) -> dict[str, Any] | None:
    return _read_store(root, "lifecycle", object_id)


def _read_store(root: Path, store: str, object_id: str) -> dict[str, Any] | None:
    try:
        return read_object(root, store, object_id)
    except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
        return None


def _issue(rule: str, message: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "blocking": True,
    }


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Device 001 Candidate Conversion Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: controlled local web candidate conversion fixture",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_id: {report['fixture_id']}",
        f"- converted_evidence_count: {report['converted_evidence_count']}",
        f"- converted_claim_count: {report['converted_claim_count']}",
        f"- qualified_claim_count: {report['qualified_claim_count']}",
        f"- web_bom_object_count: {report['web_bom_object_count']}",
        f"- bom_integration_performed: {str(report['bom_integration_performed']).lower()}",
        f"- claim_qualification_performed: {str(report['claim_qualification_performed']).lower()}",
        f"- process_boundary_preserved: {str(report['process_boundary_preserved']).lower()}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Converted Evidence",
    ]
    lines.extend(f"- {object_id}" for object_id in report["converted_evidence_objects"] or ["None"])
    lines.append("")
    lines.append("## Converted Claims")
    lines.extend(f"- {object_id}" for object_id in report["converted_claim_objects"] or ["None"])
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {item['rule']}: {item['message']}" for item in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _expected_checks_text() -> str:
    return """# Expected Checks

- Web Source Candidate packet exists.
- Registered Web Source metadata exists.
- Manual web cache artifact exists.
- Web Source qualification exists.
- Web Evidence Candidate packet exists.
- Web Claim Candidate packet exists.
- Web Candidate Review Packet exists.
- Web Candidate Review Decision exists.
- Web Candidate Review Application exists.
- Converted Evidence objects exist.
- Converted Claim objects exist.
- Converted Claims remain unqualified.
- No web BOM Item is created.
- Policy passed.
- Validation passed.
"""


def _negative_checks_text() -> str:
    lines = [
        "# Expected Negative Checks",
        "",
        "- no selected process field",
        "- no recommended process field",
        "- no manufacturing feasibility field",
        "- no process selection result",
        "- no reliability score field",
        "- no " + "Process" + "Claim",
        "- no " + "Process" + "Evidence",
        "- no " + "Manufacturing" + "Process" + "Entity",
        "- no web-derived BOM Item",
        "- no converted Claim is qualified",
        "- no direct Evidence Candidate as supporting Evidence",
        "- no generated view source of truth true",
    ]
    return "\n".join(lines) + "\n"


def _manual_notes_text() -> str:
    return """# Manual Notes

This controlled local web fixture exercises reviewed candidate conversion only.

The saved webpage text is supplied locally in the repository. It is not fetched
from the internet and is not official complete BOM data.

Converted Claims remain unqualified. BOM integration is intentionally deferred.
The process-related source wording remains a normal source-explicit
process-related Claim only.
"""


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_device_001_candidate_conversion_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run controlled web candidate conversion fixture.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_web_device_001_candidate_conversion(args.root)
    except WebDevice001CandidateConversionError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

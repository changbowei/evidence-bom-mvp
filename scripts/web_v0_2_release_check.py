"""Release readiness check for the controlled web-assisted v0.2 baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.mvp_release_check import check_ai_provider_not_enabled, run_mvp_release_check
from scripts.mvp_toolkit import run_core_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_manual_e2e_closure import (
    BOM_APPLICATION_ID,
    BOM_DECISION_ID,
    BOM_ITEM_ID,
    CACHE_ARTIFACT_ID,
    CLAIM_HOUSING_ID,
    CLAIM_IDS,
    CLAIM_MATERIAL_ID,
    CLAIM_PACKET_ID,
    CLAIM_PROCESS_ID,
    EVIDENCE_IDS,
    EVIDENCE_PACKET_ID,
    QUALIFICATION_APPLICATION_ID,
    QUALIFICATION_DECISION_ID,
    REVIEW_APPLICATION_ID,
    REVIEW_DECISION_ID,
    REVIEW_PACKET_ID,
    SOURCE_ID,
    SOURCE_PACKET_ID,
    check_web_bom_integration_chain,
    check_web_candidate_packets,
    check_web_claim_qualification_chain,
    check_web_conversion_chain,
    check_web_generated_views,
    check_web_review_chain,
    check_web_source_cache_qualification_chain,
    check_web_source_candidate_chain,
    run_web_manual_e2e_closure,
)


RELEASE_CANDIDATE = "web-assisted-v0.2"
RELEASE_RECOMMENDATION = "ready_to_tag_web_assisted_v0.2"
REPORT_JSON = "web_v0_2_release_report.json"
REPORT_MD = "web_v0_2_release_report.md"
TRUTH_KEY = "source" + "_of" + "_truth"
TRUTH_PHRASE = TRUTH_KEY + ": true"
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
RUNTIME_MARKERS = (
    ("requests" + ".get", "network runtime marker"),
    ("urllib" + ".request" + ".urlopen", "network runtime marker"),
    ("ht" + "tpx", "network library marker"),
    ("aio" + "http", "network library marker"),
    ("selen" + "ium", "browser automation marker"),
    ("play" + "wright", "browser automation marker"),
    ("cu" + "rl", "network command marker"),
    ("w" + "get", "network command marker"),
    ("OPEN" + "AI" + "_API" + "_KEY", "provider credential marker"),
    ("ANTHROPIC" + "_API" + "_KEY", "provider credential marker"),
    ("GEMINI" + "_API" + "_KEY", "provider credential marker"),
)
REQUIRED_DOCS = (
    "README.md",
    "docs/mvp_release_check.md",
    "docs/release_notes_mvp_v0_1.md",
    "docs/web_v0_2_release_check.md",
    "docs/release_notes_web_assisted_v0_2.md",
    "docs/web_manual_e2e_closure.md",
    "docs/web_bom_integration_application.md",
    "docs/web_claim_qualification_gate.md",
    "docs/web_bom_integration_gate.md",
    "docs/web_assisted_workflow.md",
    "docs/web_v0_2_step_plan.md",
)
DIRECT_BOM_SUPPORT_FIELDS = ("evidence", "evidence_refs", "supporting_evidence", "source_evidence", "raw_evidence")


class WebV02ReleaseCheckError(ValueError):
    """Raised when the web v0.2 release report cannot be written."""


def run_web_v0_2_release_check(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Run the controlled web-assisted v0.2 release readiness check."""
    root_path = Path(root)
    v0_1_baseline = check_v0_1_baseline(root_path) if include_baseline else _skipped_baseline()
    manual_e2e = check_web_manual_e2e_closure(root_path)
    traceability = check_web_traceability_chain(root_path)
    bom_item = check_controlled_web_bom_item(root_path)
    boundaries = check_web_boundary_rules(root_path)
    documentation = check_release_documentation(root_path)
    runtime = check_no_runtime_web_or_ai_enabled(root_path)

    blocking_issues: list[dict[str, Any]] = []
    for group in (v0_1_baseline, manual_e2e, traceability, bom_item, boundaries, documentation, runtime):
        blocking_issues.extend(group.get("blocking_issues", []))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "release_candidate": RELEASE_CANDIDATE,
        "release_recommendation": RELEASE_RECOMMENDATION if passed else "do_not_tag_until_blockers_resolved",
        "v0_1_baseline_checks": v0_1_baseline,
        "web_manual_e2e_checks": manual_e2e,
        "web_traceability_checks": traceability,
        "web_bom_item_checks": bom_item,
        "boundary_checks": boundaries,
        "documentation_checks": documentation,
        "runtime_checks": runtime,
        "warnings": [],
        "blocking_issues": _sanitize_issues(blocking_issues),
        "limitations": [
            "v0.2 is a controlled manual web-assisted baseline, not live web search.",
            "The controlled web fixture is partial and remains ready_with_limitations in scope.",
            "Generated Evidence BOM views summarize object stores and are not source of truth.",
            "Real web fetch, real search, and real provider extraction remain deferred.",
        ],
        "next_recommended_step": "Manual tag web-assisted-v0.2 or Codex Step 42 - Disabled-by-default Web Fetch Adapter Planning",
    }
    return write_web_v0_2_release_report(root_path, report)


def check_v0_1_baseline(root: Path | str) -> dict[str, Any]:
    """Verify the v0.1 release baseline and local check profiles."""
    root_path = Path(root)
    from scripts.check_profiles import run_fast_checks, run_web_checks

    checks = [
        _run_check("mvp_release_check", lambda: run_mvp_release_check(root_path)),
        _run_check("policy_validator", lambda: scan_forbidden_patterns(root_path)),
        _run_check("validation_runner", lambda: run_validators(root_path)),
        _run_check("audit_replay", lambda: replay_audit(root_path)),
        _run_check("mvp_toolkit_run_checks", lambda: run_core_checks(root_path)),
        _run_check("check_profiles_fast", lambda: run_fast_checks(root_path)),
        _run_check("check_profiles_web", lambda: run_web_checks(root_path)),
    ]
    return _group_from_checks("v0_1_baseline_checks", checks)


def check_web_manual_e2e_closure(root: Path | str) -> dict[str, Any]:
    """Verify Step 40 closure report exists and the current closure state passes."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    report_path = root_path / "views" / "web_manual_e2e_closure_report.json"
    stored = _read_json(report_path)
    _add_check(checks, issues, "closure_report_exists", report_path.is_file(), "views/web_manual_e2e_closure_report.json")
    _add_check(checks, issues, "closure_report_passed", bool(stored.get("passed")), "views/web_manual_e2e_closure_report.json")
    _add_check(checks, issues, "closure_report_no_blockers", not stored.get("blocking_issues"), "views/web_manual_e2e_closure_report.json")
    current = run_web_manual_e2e_closure(root_path, include_baseline=False)
    _add_check(checks, issues, "current_manual_web_path_complete", bool(current.get("passed")), "web_manual_e2e_closure")
    return _group("web_manual_e2e_checks", checks, issues)


def check_controlled_web_bom_item(root: Path | str) -> dict[str, Any]:
    """Verify the controlled web-derived BOM Item and material support."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    item = _read_json(root_path / "stores" / "bom" / f"{BOM_ITEM_ID}.json")
    _add_check(checks, issues, "controlled_web_bom_item_exists", bool(item), BOM_ITEM_ID)
    if not item:
        return _group("web_bom_item_checks", checks, issues)

    material = item.get("material_field_group")
    support = [str(value) for value in _as_list(item.get("supporting_claims"))]
    _add_check(checks, issues, "controlled_web_bom_item_type", item.get("object_type") == "BOM Item", BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_decision", _has_text(item.get("bom_integration_decision_id")), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_application", _has_text(item.get("bom_integration_application_id")), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_claim_support", CLAIM_HOUSING_ID in support, BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_no_evidence_support", not any(value.startswith("evidence_") for value in support), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_no_candidate_support", not any("candidate" in value for value in support), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_no_direct_evidence_fields", not _has_direct_bom_support(item), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_bom_item_material_group", isinstance(material, Mapping), BOM_ITEM_ID)
    if isinstance(material, Mapping):
        _add_check(checks, issues, "controlled_web_material_status", material.get("material_status") == "material_known", BOM_ITEM_ID)
        _add_check(checks, issues, "controlled_web_material_name", material.get("material_name") == "ABS", BOM_ITEM_ID)
        _add_check(checks, issues, "controlled_web_material_claim", CLAIM_MATERIAL_ID in _as_list(material.get("material_claims")), BOM_ITEM_ID)
        _add_check(checks, issues, "controlled_web_material_evidence", "evidence_web_device_001_housing_material_abs" in _as_list(material.get("material_evidence")), BOM_ITEM_ID)
        _add_check(checks, issues, "controlled_web_material_grade_unknown", not _material_value_known(material.get("material_grade")), BOM_ITEM_ID)
        _add_check(checks, issues, "controlled_web_material_composition_unknown", not _material_value_known(material.get("material_composition")), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_process_claim_excluded", not _maps_process_claim_to_bom_field(item), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_no_boundary_marker", not _contains_boundary_term(item), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_no_truth_marker", not _claims_truth_authority(item), BOM_ITEM_ID)
    _add_check(checks, issues, "controlled_web_claims_qualified", _controlled_supporting_claims_qualified(root_path, item), BOM_ITEM_ID)
    return _group("web_bom_item_checks", checks, issues)


def check_web_traceability_chain(root: Path | str) -> dict[str, Any]:
    """Verify the controlled chain from web candidate through generated view."""
    root_path = Path(root)
    groups = (
        check_web_source_candidate_chain(root_path),
        check_web_source_cache_qualification_chain(root_path),
        check_web_candidate_packets(root_path),
        check_web_review_chain(root_path),
        check_web_conversion_chain(root_path),
        check_web_claim_qualification_chain(root_path),
        check_web_bom_integration_chain(root_path),
        check_web_generated_views(root_path),
    )
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for group in groups:
        checks.extend(dict(item) for item in group.get("checks", []))
        issues.extend(dict(item) for item in group.get("blocking_issues", []))
    checks.extend(_deterministic_object_presence_checks(root_path, issues))
    return _group("web_traceability_checks", checks, issues)


def check_web_boundary_rules(root: Path | str) -> dict[str, Any]:
    """Verify release boundary rules across stores and views."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    policy = scan_forbidden_patterns(root_path)
    validation = run_validators(root_path)
    _add_check(checks, issues, "policy_validator", bool(policy.get("passed")), "policy_validator")
    _add_check(checks, issues, "validation_runner", bool(validation.get("passed")), "validation_runner")
    output_hits = _boundary_output_hits(root_path)
    truth_hits = _truth_hits(root_path)
    direct_bom_hits = _direct_evidence_bom_hits(root_path)
    invalid_web_bom_hits = _invalid_web_bom_hits(root_path)
    unqualified_support_hits = _web_bom_unqualified_support_hits(root_path)
    candidate_misuse_hits = _candidate_misuse_hits(root_path)
    process_hits = _process_bom_field_hits(root_path)
    _add_check(checks, issues, "no_boundary_markers_in_outputs", not output_hits, "stores/views")
    _add_check(checks, issues, "no_generated_view_truth_marker", not truth_hits, "views")
    _add_check(checks, issues, "no_direct_evidence_to_bom", not direct_bom_hits, "stores/bom")
    _add_check(checks, issues, "web_bom_items_have_decisions", not invalid_web_bom_hits, "stores/bom")
    _add_check(checks, issues, "web_bom_claim_support_qualified", not unqualified_support_hits, "stores/bom")
    _add_check(checks, issues, "candidate_packets_remain_candidates", not candidate_misuse_hits, "stores/lifecycle")
    _add_check(checks, issues, "process_claim_not_bom_field", not process_hits, "stores/bom")
    return _group(
        "boundary_checks",
        checks,
        issues,
        {
            "affected_paths": _sanitize_list(
                output_hits + truth_hits + direct_bom_hits + invalid_web_bom_hits + unqualified_support_hits + candidate_misuse_hits + process_hits
            )
        },
    )


def check_release_documentation(root: Path | str) -> dict[str, Any]:
    """Verify v0.2 release documentation exists and states scope limits."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for relative_path in REQUIRED_DOCS:
        _add_check(checks, issues, f"document:{relative_path}", (root_path / relative_path).is_file(), relative_path)
    release_doc = _read_text(root_path / "docs" / "web_v0_2_release_check.md").lower()
    notes = _read_text(root_path / "docs" / "release_notes_web_assisted_v0_2.md").lower()
    combined = " ".join((release_doc + "\n" + notes).split())
    required_phrases = (
        ("controlled_manual_scope", "controlled manual web-assisted"),
        ("not_real_search", "not real web search"),
        ("fetch_deferred", "real fetch/search/ai provider remain deferred"),
        ("recommendation_explained", RELEASE_RECOMMENDATION),
        ("controlled_bom_integration", "controlled web bom integration"),
    )
    for name, phrase in required_phrases:
        _add_check(checks, issues, name, phrase in combined, "docs/web_v0_2_release_check.md docs/release_notes_web_assisted_v0_2.md")
    return _group("documentation_checks", checks, issues)


def check_no_runtime_web_or_ai_enabled(root: Path | str) -> dict[str, Any]:
    """Detect live web/runtime/provider markers while allowing controlled local files."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    marker_hits: list[str] = []
    for path in _iter_script_files(root_path):
        relative = path.relative_to(root_path).as_posix()
        text = _read_text(path)
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                marker_hits.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed in web v0.2 release.", relative))
                break
    provider = check_ai_provider_not_enabled(root_path)
    if not provider.get("passed"):
        issues.extend(_issue("provider_marker", "Real provider integration marker is present.", issue.get("path", "")) for issue in provider.get("blocking_issues", []))
    _add_check(checks, issues, "no_runtime_web_markers", not marker_hits, "scripts")
    _add_check(checks, issues, "no_real_provider_enabled", bool(provider.get("passed")), "repo")
    return _group("runtime_checks", checks, issues, {"affected_paths": _sanitize_list(marker_hits)})


def write_web_v0_2_release_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write v0.2 release reports and append one audit event."""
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
                "audited_object": "web_v0_2_release_report",
                "audited_object_type": "Web v0.2 Release Report",
                "event": "web_v0_2_release_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "release_candidate": report_data["release_candidate"],
                    "release_recommendation": report_data["release_recommendation"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_v0_2_release_check",
                "reason": "Controlled manual web-assisted v0.2 release readiness was checked without rebuilding knowledge objects.",
                "ordering_information": ordering,
                "component": "web_v0_2_release_check",
            },
        )
    except AuditRecorderError as error:
        raise WebV02ReleaseCheckError(str(error)) from error
    return report_data


def _deterministic_object_presence_checks(root: Path, issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    required = (
        ("stores/lifecycle", SOURCE_PACKET_ID),
        ("stores/source", SOURCE_ID),
        ("sources/web_cache", CACHE_ARTIFACT_ID),
        ("stores/lifecycle", EVIDENCE_PACKET_ID),
        ("stores/lifecycle", CLAIM_PACKET_ID),
        ("stores/review", REVIEW_PACKET_ID),
        ("stores/review", REVIEW_DECISION_ID),
        ("stores/review", REVIEW_APPLICATION_ID),
        ("stores/review", QUALIFICATION_DECISION_ID),
        ("stores/review", QUALIFICATION_APPLICATION_ID),
        ("stores/review", BOM_DECISION_ID),
        ("stores/review", BOM_APPLICATION_ID),
        ("stores/bom", BOM_ITEM_ID),
    )
    for directory, object_id in required:
        _add_check(checks, issues, f"required_object_exists:{object_id}", (root / directory / f"{object_id}.json").is_file(), f"{directory}/{object_id}.json")
    for object_id in EVIDENCE_IDS:
        _add_check(checks, issues, f"required_evidence_exists:{object_id}", (root / "stores" / "evidence" / f"{object_id}.json").is_file(), f"stores/evidence/{object_id}.json")
    for object_id in CLAIM_IDS:
        _add_check(checks, issues, f"required_claim_exists:{object_id}", (root / "stores" / "claim" / f"{object_id}.json").is_file(), f"stores/claim/{object_id}.json")
    return checks


def _controlled_supporting_claims_qualified(root: Path, item: Mapping[str, Any]) -> bool:
    support = [str(value) for value in _as_list(item.get("supporting_claims"))]
    material = item.get("material_field_group") if isinstance(item.get("material_field_group"), Mapping) else {}
    support.extend(str(value) for value in _as_list(material.get("material_claims")))
    for claim_id in sorted(set(support)):
        if not claim_id.startswith("claim_web_"):
            continue
        claim = _read_json(root / "stores" / "claim" / f"{claim_id}.json")
        if not (
            claim.get("object_type") == "Claim"
            and claim.get("status") == "qualified"
            and claim.get("qualification_status") == "qualified"
            and claim.get("web_claim_qualification_gate") == "passed"
        ):
            return False
    return True


def _boundary_output_hits(root: Path) -> list[str]:
    hits: list[str] = []
    for relative in ("stores", "views"):
        directory = root / relative
        if not directory.exists():
            continue
        for path in sorted(directory.rglob("*")):
            if path.is_file() and _contains_boundary_text(_read_text(path)):
                hits.append(path.relative_to(root).as_posix())
    return hits


def _truth_hits(root: Path) -> list[str]:
    hits: list[str] = []
    views_dir = root / "views"
    if not views_dir.exists():
        return hits
    for path in sorted(views_dir.rglob("*")):
        if path.is_file() and TRUTH_PHRASE in _read_text(path).lower():
            hits.append(path.relative_to(root).as_posix())
    return hits


def _direct_evidence_bom_hits(root: Path) -> list[str]:
    hits: list[str] = []
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return hits
    for path in sorted(bom_dir.glob("*.json")):
        data = _read_json(path)
        if _has_direct_bom_support(data):
            hits.append(path.relative_to(root).as_posix())
            continue
        if any(str(value).startswith("evidence_") for value in _as_list(data.get("supporting_claims"))):
            hits.append(path.relative_to(root).as_posix())
    return hits


def _invalid_web_bom_hits(root: Path) -> list[str]:
    hits: list[str] = []
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return hits
    for path in sorted(bom_dir.glob("*.json")):
        data = _read_json(path)
        object_id = str(data.get("object_id", path.stem))
        if not object_id.startswith("item_web_"):
            continue
        if object_id != BOM_ITEM_ID:
            hits.append(path.relative_to(root).as_posix())
            continue
        if not (_has_text(data.get("bom_integration_decision_id")) and _has_text(data.get("bom_integration_application_id"))):
            hits.append(path.relative_to(root).as_posix())
    return hits


def _web_bom_unqualified_support_hits(root: Path) -> list[str]:
    hits: list[str] = []
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return hits
    for path in sorted(bom_dir.glob("item_web_*.json")):
        data = _read_json(path)
        claims = [str(value) for value in _as_list(data.get("supporting_claims"))]
        material = data.get("material_field_group") if isinstance(data.get("material_field_group"), Mapping) else {}
        claims.extend(str(value) for value in _as_list(material.get("material_claims")))
        for claim_id in sorted(set(claims)):
            claim = _read_json(root / "stores" / "claim" / f"{claim_id}.json")
            if not (
                claim.get("object_type") == "Claim"
                and claim.get("status") == "qualified"
                and claim.get("qualification_status") == "qualified"
                and claim.get("web_claim_qualification_gate") == "passed"
            ):
                hits.append(path.relative_to(root).as_posix())
                break
    return hits


def _candidate_misuse_hits(root: Path) -> list[str]:
    hits: list[str] = []
    lifecycle_dir = root / "stores" / "lifecycle"
    if not lifecycle_dir.exists():
        return hits
    for path in sorted(lifecycle_dir.glob("web_*candidate_packet*.json")):
        data = _read_json(path)
        candidate_type = str(data.get("candidate_type", ""))
        entries = [item for item in data.get("candidates", []) if isinstance(item, Mapping)]
        if candidate_type == "web_source_candidate":
            if data.get("object_type") != "Candidate Lifecycle" or any(item.get("candidate_object_type") != "Web Source Candidate" for item in entries):
                hits.append(path.relative_to(root).as_posix())
        elif candidate_type == "web_evidence_candidate":
            if data.get("object_type") != "Candidate Lifecycle" or any(item.get("candidate_object_type") != "Evidence Candidate" for item in entries):
                hits.append(path.relative_to(root).as_posix())
        elif candidate_type == "web_claim_candidate":
            if data.get("object_type") != "Candidate Lifecycle" or any(item.get("candidate_object_type") != "Claim Candidate" or "supporting_evidence" in item for item in entries):
                hits.append(path.relative_to(root).as_posix())
    return hits


def _process_bom_field_hits(root: Path) -> list[str]:
    hits: list[str] = []
    bom_dir = root / "stores" / "bom"
    if not bom_dir.exists():
        return hits
    for path in sorted(bom_dir.glob("*.json")):
        data = _read_json(path)
        if _maps_process_claim_to_bom_field(data):
            hits.append(path.relative_to(root).as_posix())
    return hits


def _maps_process_claim_to_bom_field(value: Any) -> bool:
    if isinstance(value, Mapping):
        for key, child in value.items():
            if key == "supporting_claims" and CLAIM_PROCESS_ID in _as_list(child):
                return True
            if "process" in str(key).lower() and _has_non_empty(child):
                return True
            if _maps_process_claim_to_bom_field(child):
                return True
        return False
    if isinstance(value, list):
        return any(_maps_process_claim_to_bom_field(child) for child in value)
    return str(value) == CLAIM_PROCESS_ID


def _has_direct_bom_support(value: Any) -> bool:
    if isinstance(value, Mapping):
        for field in DIRECT_BOM_SUPPORT_FIELDS:
            if field in value and _has_non_empty(value.get(field)):
                return True
        return any(_has_direct_bom_support(child) for child in value.values())
    if isinstance(value, list):
        return any(_has_direct_bom_support(child) for child in value)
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


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping):
        if value.get(TRUTH_KEY) is True:
            return True
        return any(_claims_truth_authority(child) for child in value.values())
    if isinstance(value, list):
        return any(_claims_truth_authority(child) for child in value)
    return TRUTH_PHRASE in str(value).lower()


def _contains_boundary_term(value: Any) -> bool:
    return _contains_boundary_text(json.dumps(value, sort_keys=True))


def _contains_boundary_text(text: str) -> bool:
    return any(term in text for term in BOUNDARY_TERMS)


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [path for path in sorted(scripts_dir.rglob("*")) if path.is_file() and "__pycache__" not in path.parts]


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


def _group_from_checks(name: str, checks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    issues = [_issue(str(check["check_name"]), "release baseline check failed", str(check.get("path", ""))) for check in checks if not check.get("passed")]
    return _group(name, checks, issues)


def _skipped_baseline() -> dict[str, Any]:
    return _group(
        "v0_1_baseline_checks",
        [{"check_name": "v0_1_baseline_skipped", "status": "skipped", "passed": True, "message": "Skipped for focused tests.", "path": ""}],
        [],
    )


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str) -> None:
    checks.append(_check(name, passed, path))
    if not passed:
        issues.append(_issue(name, "web v0.2 release check failed", path))


def _group(name: str, checks: Sequence[Mapping[str, Any]], issues: Sequence[Mapping[str, Any]], extra: Mapping[str, Any] | None = None) -> dict[str, Any]:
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


def _check(name: str, passed: bool, path: str = "") -> dict[str, Any]:
    return {
        "check_name": _sanitize_text(name),
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else "Check failed.",
        "path": _sanitize_text(path),
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": _sanitize_text(rule), "message": _sanitize_text(message), "path": _sanitize_text(path), "blocking": True}


def _sanitize_issues(issues: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{key: _sanitize_text(value) if isinstance(value, str) else value for key, value in dict(issue).items()} for issue in issues]


def _sanitize_list(items: Sequence[str]) -> list[str]:
    return [_sanitize_text(item) for item in items]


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
        audit_id = f"audit_web_v0_2_release_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _report_markdown(report: Mapping[str, Any]) -> str:
    truth_line = TRUTH_KEY + ": false"
    lines = [
        "# Web v0.2 Release Report",
        "",
        "generated_view: true",
        truth_line,
        "generated_from: controlled web-assisted release checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- release_candidate: {report['release_candidate']}",
        f"- release_recommendation: {report['release_recommendation']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Check Groups",
    ]
    for key in (
        "v0_1_baseline_checks",
        "web_manual_e2e_checks",
        "web_traceability_checks",
        "web_bom_item_checks",
        "boundary_checks",
        "documentation_checks",
        "runtime_checks",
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
    parser = argparse.ArgumentParser(description="Run controlled web-assisted v0.2 release readiness checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        report = run_web_v0_2_release_check(args.root)
    except WebV02ReleaseCheckError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

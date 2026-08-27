"""Disabled-by-default mock search result adapter.

Step 45 accepts local JSON search result payloads only. Search results may be
converted into Web Source Candidate packets, but never into Sources, Evidence,
Claims, or BOM Items.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_source_candidate_intake import (
    INTAKE_STATUS,
    LIFECYCLE_OBJECT_TYPE,
    LIFECYCLE_STORE,
    WEB_CANDIDATE_OBJECT_TYPE,
    WEB_CANDIDATE_TYPE,
    run_web_source_candidate_intake_check,
    validate_web_source_candidate_packet,
)
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


REPORT_JSON = "web_search_result_adapter_report.json"
REPORT_MD = "web_search_result_adapter_report.md"
FIXTURE_PAYLOAD = "fixtures/web_search_mock_001/search_results.json"
PROVIDER = "mock_search_result_adapter"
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
RUNTIME_MARKERS = (
    ("requests" + ".get", "network library call"),
    ("urllib" + ".request" + ".urlopen", "network library call"),
    ("ht" + "tpx", "network library marker"),
    ("aio" + "http", "network library marker"),
    ("selen" + "ium", "browser automation marker"),
    ("play" + "wright", "browser automation marker"),
    ("subprocess" + ".run" + "([\"cu" + "rl\"", "network command marker"),
    ("subprocess" + ".run" + "([\"w" + "get\"", "network command marker"),
    ("cu" + "rl " + "http", "network command marker"),
    ("w" + "get " + "http", "network command marker"),
    ("OPEN" + "AI" + "_API" + "_KEY", "provider credential marker"),
    ("ANTHROPIC" + "_API" + "_KEY", "provider credential marker"),
    ("GEMINI" + "_API" + "_KEY", "provider credential marker"),
    ("BING" + "_API" + "_KEY", "search credential marker"),
    ("GOOGLE" + "_API" + "_KEY", "search credential marker"),
    ("SERP" + "API" + "_API" + "_KEY", "search credential marker"),
    ("live" + "-search", "live search command marker"),
    ("--" + "live", "live search flag marker"),
    ("--" + "enable" + "-network", "network enable flag marker"),
    ("--" + "search" + "-api" + "-key", "search credential flag marker"),
)


class WebSearchResultAdapterError(ValueError):
    """Raised when mock search result adapter boundaries are violated."""


def load_mock_search_results(root: Path | str, input_file: Path | str) -> dict[str, Any]:
    """Load a local mock search result JSON payload."""
    path = _resolve_input_file(Path(root), input_file)
    if not path.is_file():
        raise WebSearchResultAdapterError("mock search result input file does not exist")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise WebSearchResultAdapterError("mock search result input file is invalid JSON") from error
    validation = validate_mock_search_results_payload(payload)
    if not validation["passed"]:
        raise WebSearchResultAdapterError("mock search result payload validation failed")
    return payload


def validate_mock_search_results_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate local mock search results without network access."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(payload, Mapping):
        return _validation_report([_violation("payload", "mock search result payload must be an object")], warnings)
    if payload.get("object_type") != "Mock Search Result Payload":
        violations.append(_violation("object_type", "payload must use Mock Search Result Payload object type"))
    if payload.get("live_search") is not False:
        violations.append(_violation("live_search", "mock search payload must record live_search false"))
    if payload.get("network_access") is not False:
        violations.append(_violation("network_access", "mock search payload must record network_access false"))
    for field in ("search_query", "target_device_context"):
        if not _has_text(payload.get(field)):
            violations.append(_violation(field, "required mock search payload field is missing"))
    results = payload.get("results")
    if not isinstance(results, list) or not results:
        violations.append(_violation("results", "mock search payload must include at least one result"))
        results = []
    if payload.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "mock search payload must not claim truth authority"))
    if _contains_boundary_term(payload):
        violations.append(_violation("policy_boundary", "mock search payload contains a disallowed boundary marker"))
    if _claims_evidence(payload):
        violations.append(_violation("evidence_boundary", "mock search payload must not claim Evidence status"))
    if _claims_direct_source(payload):
        violations.append(_violation("source_boundary", "mock search payload must not claim direct Source creation"))
    if _claims_claim_creation(payload):
        violations.append(_violation("claim_boundary", "mock search payload must not claim Claim creation"))
    if _claims_direct_bom(payload):
        violations.append(_violation("bom_boundary", "mock search payload must not claim BOM creation"))

    for index, result in enumerate(results):
        _validate_result(payload, result, index, violations)
    return _validation_report(violations, warnings)


def build_search_result_candidates(root: Path | str, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Build internal Search Result Candidate records from a valid payload."""
    validation = validate_mock_search_results_payload(payload)
    if not validation["passed"]:
        raise WebSearchResultAdapterError("mock search result payload validation failed")
    candidates = []
    for index, result in enumerate(payload.get("results", []), start=1):
        result_id = str(result.get("result_id") or f"mock_result_{index:03d}")
        candidate = {
            "candidate_object_type": "Search Result Candidate",
            "result_id": result_id,
            "search_query": str(payload.get("search_query", "")),
            "target_device_context": str(payload.get("target_device_context", "")),
            "result_title": str(result.get("result_title", "")),
            "result_url": str(result.get("result_url", "")),
            "result_snippet": str(result.get("result_snippet", "")),
            "rank": result.get("rank", index),
            "source_type_hint": str(result.get("source_type_hint") or "webpage"),
            "live_search": False,
            "network_access": False,
            "candidate_status": "candidate",
            "evidence_status": "not_evidence",
            "source_status": "not_source",
            "qualification_required": True,
            "cache_required": True,
            "notes": "Mock search result metadata only. URL and snippet are not Evidence.",
        }
        result_validation = validate_search_result_candidate(candidate)
        if not result_validation["passed"]:
            raise WebSearchResultAdapterError("search result candidate validation failed")
        candidates.append(candidate)
    return candidates


def validate_search_result_candidate(candidate: Mapping[str, Any]) -> dict[str, Any]:
    """Validate a Search Result Candidate remains metadata only."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(candidate, Mapping):
        return _validation_report([_violation("candidate", "search result candidate must be an object")], warnings)
    if candidate.get("candidate_object_type") != "Search Result Candidate":
        violations.append(_violation("candidate_object_type", "candidate must use Search Result Candidate object type"))
    for field in ("result_id", "search_query", "target_device_context", "result_title", "result_url"):
        if not _has_text(candidate.get(field)):
            violations.append(_violation(field, "required search result candidate field is missing"))
    if candidate.get("live_search") is not False:
        violations.append(_violation("live_search", "search result candidate must record live_search false"))
    if candidate.get("network_access") is not False:
        violations.append(_violation("network_access", "search result candidate must record network_access false"))
    if candidate.get("candidate_status") != "candidate":
        violations.append(_violation("candidate_status", "search result candidate status must be candidate"))
    if candidate.get("evidence_status") != "not_evidence":
        violations.append(_violation("evidence_status", "search result candidate must not be Evidence"))
    if candidate.get("source_status") != "not_source":
        violations.append(_violation("source_status", "search result candidate must not be Source"))
    for field in ("qualification_required", "cache_required"):
        if candidate.get(field) is not True:
            violations.append(_violation(field, "search result candidate must require later qualification and cache"))
    if candidate.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "search result candidate must not claim truth authority"))
    if _contains_boundary_term(candidate):
        violations.append(_violation("policy_boundary", "search result candidate contains a disallowed boundary marker"))
    if _claims_evidence(candidate):
        violations.append(_violation("evidence_boundary", "search result candidate must not claim Evidence status"))
    if _claims_direct_source(candidate):
        violations.append(_violation("source_boundary", "search result candidate must not claim direct Source creation"))
    if _claims_claim_creation(candidate):
        violations.append(_violation("claim_boundary", "search result candidate must not claim Claim creation"))
    if _claims_direct_bom(candidate):
        violations.append(_violation("bom_boundary", "search result candidate must not claim BOM creation"))
    return _validation_report(violations, warnings)


def convert_search_results_to_web_source_candidate_packet(
    root: Path | str,
    payload: Mapping[str, Any],
    packet_id: str | None = None,
) -> dict[str, Any]:
    """Write a Web Source Candidate packet from local mock search results."""
    root_path = Path(root)
    candidates = build_search_result_candidates(root_path, payload)
    resolved_packet_id = packet_id or "web_source_candidate_packet_mock_search_001"
    _validate_object_id(resolved_packet_id, "packet_id")
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{resolved_packet_id}.json"
    if packet_path.exists():
        raise WebSearchResultAdapterError("mock search Web Source Candidate packet already exists")

    web_candidates = []
    for index, candidate in enumerate(candidates, start=1):
        web_candidates.append(
            {
                "candidate_object_type": WEB_CANDIDATE_OBJECT_TYPE,
                "candidate_id": f"{resolved_packet_id}_candidate_{index:03d}",
                "search_query": candidate["search_query"],
                "result_title": candidate["result_title"],
                "result_url": candidate["result_url"],
                "result_snippet": candidate["result_snippet"],
                "discovered_at": _now(),
                "discovery_method": "mock_search_result_adapter",
                "proposed_source_type": candidate["source_type_hint"],
                "target_device_context": candidate["target_device_context"],
                "applicability_hint": "unknown",
                "authority_hint": "unknown",
                "risk_flags": ["mock_search_result"],
                "candidate_status": "candidate",
                "qualification_required": True,
                "cache_required": True,
                "audit_required": True,
                "notes": "Created from local mock search result metadata. URL and snippet are not Evidence.",
                "search_result_candidate_id": candidate["result_id"],
                "source_status": "not_source",
                "evidence_status": "not_evidence",
            }
        )

    packet = {
        "object_type": LIFECYCLE_OBJECT_TYPE,
        "object_id": resolved_packet_id,
        "candidate_type": WEB_CANDIDATE_TYPE,
        "status": INTAKE_STATUS,
        "lifecycle_target": WEB_CANDIDATE_TYPE,
        "current_state": INTAKE_STATUS,
        "previous_state": "none",
        "resulting_state": INTAKE_STATUS,
        "transition_reason": "Local mock search results converted into Web Source Candidates for later qualification and caching.",
        "provider": PROVIDER,
        "candidates": web_candidates,
    }
    packet_validation = validate_web_source_candidate_packet(packet)
    if not packet_validation["passed"]:
        raise WebSearchResultAdapterError("Web Source Candidate packet validation failed")
    audit_id, ordering = _next_audit_id(root_path, resolved_packet_id, "converted")
    packet["audit_event"] = audit_id
    try:
        created = create_object(root_path, LIFECYCLE_STORE, resolved_packet_id, packet)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": resolved_packet_id,
                "audited_object_type": LIFECYCLE_OBJECT_TYPE,
                "event": "mock_search_results_converted_to_web_source_candidates",
                "prior_state": {"object_id": resolved_packet_id, "status": "not_created"},
                "resulting_state": created,
                "trigger": "web_search_result_adapter",
                "reason": "Local mock search result metadata was converted into candidate-only Web Source Candidates.",
                "ordering_information": ordering,
                "component": "web_search_result_adapter",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebSearchResultAdapterError(str(error)) from error
    return created


def write_search_result_adapter_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write adapter report files and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path, "web_search_result_adapter_report", "check")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_search_result_adapter_report",
                "audited_object_type": "Web Search Result Adapter Report",
                "event": "web_search_result_adapter_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "live_search_enabled": report_data["live_search_enabled"],
                    "network_access_allowed": report_data["network_access_allowed"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_search_result_adapter",
                "reason": "Mock search result adapter boundaries were checked without live search or network access.",
                "ordering_information": ordering,
                "component": "web_search_result_adapter",
            },
        )
    except AuditRecorderError as error:
        raise WebSearchResultAdapterError(str(error)) from error
    return report_data


def run_web_search_result_adapter_check(root: Path | str) -> dict[str, Any]:
    """Validate Step 45 mock search adapter boundaries and write a report."""
    root_path = Path(root)
    runtime = _check_no_live_search_runtime(root_path)
    fixture = _fixture_payload_status(root_path)
    intake = _run_check("web_source_candidate_intake_check", lambda: run_web_source_candidate_intake_check(root_path))
    fetch = _run_check("web_fetch_adapter_check", lambda: run_web_fetch_adapter_check(root_path))
    release = _run_check("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=False))
    packets = list_search_result_candidate_packets(root_path)
    packet_validation = _validate_search_result_packets(root_path, packets)
    source_count = _count_adapter_created_objects(root_path, "source")
    evidence_count = _count_adapter_created_objects(root_path, "evidence")
    claim_count = _count_adapter_created_objects(root_path, "claim")
    bom_count = _count_adapter_created_objects(root_path, "bom")

    blocking_issues: list[dict[str, Any]] = []
    blocking_issues.extend(runtime["blocking_issues"])
    blocking_issues.extend(fixture["blocking_issues"])
    blocking_issues.extend(packet_validation["blocking_issues"])
    for check in (intake, fetch, release):
        if not check["passed"]:
            blocking_issues.append(_issue(check["check_name"], check["message"], check["check_name"]))
    if source_count:
        blocking_issues.append(_issue("source_object_created_count", "search result adapter must not create Source objects", "stores/source"))
    if evidence_count:
        blocking_issues.append(_issue("evidence_created_count", "search result adapter must not create Evidence objects", "stores/evidence"))
    if claim_count:
        blocking_issues.append(_issue("claim_created_count", "search result adapter must not create Claim objects", "stores/claim"))
    if bom_count:
        blocking_issues.append(_issue("bom_created_count", "search result adapter must not create BOM objects", "stores/bom"))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "live_search_enabled": False,
        "network_access_allowed": False,
        "mock_payload_count": 1 if fixture["passed"] else 0,
        "search_result_candidate_count": fixture["candidate_count"],
        "web_source_candidate_packet_count": len(packets),
        "source_object_created_count": source_count,
        "evidence_created_count": evidence_count,
        "claim_created_count": claim_count,
        "bom_created_count": bom_count,
        "boundary_checks": fixture["checks"] + packet_validation["checks"] + [intake, fetch, release],
        "runtime_checks": runtime["checks"],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 45 supports local mock search result JSON only.",
            "Search results, snippets, and URLs are not Evidence.",
            "The adapter can create Web Source Candidate packets only; Source registration and all downstream steps remain separate.",
        ],
        "next_recommended_step": "Codex Step 46 - Mocked Search-to-Source-Candidate Demo Closure",
    }
    return write_search_result_adapter_report(root_path, report)


def list_search_result_candidate_packets(root: Path | str) -> list[str]:
    """List lifecycle packets created by the mock search result adapter."""
    root_path = Path(root)
    try:
        lifecycle_ids = list_objects(root_path, LIFECYCLE_STORE)
    except ObjectStoreError as error:
        raise WebSearchResultAdapterError(str(error)) from error
    packet_ids = []
    for object_id in lifecycle_ids:
        try:
            data = read_object(root_path, LIFECYCLE_STORE, object_id)
        except Exception:
            continue
        if data.get("object_type") == LIFECYCLE_OBJECT_TYPE and data.get("candidate_type") == WEB_CANDIDATE_TYPE and data.get("provider") == PROVIDER:
            packet_ids.append(object_id)
    return sorted(packet_ids)


def _validate_result(payload: Mapping[str, Any], result: Any, index: int, violations: list[dict[str, Any]]) -> None:
    prefix = f"results[{index}]"
    if not isinstance(result, Mapping):
        violations.append(_violation(prefix, "mock search result must be an object"))
        return
    for field in ("result_title", "result_url"):
        if not _has_text(result.get(field)):
            violations.append(_violation(f"{prefix}.{field}", "required mock search result field is missing"))
    if result.get(TRUTH_KEY) is True:
        violations.append(_violation(f"{prefix}.{TRUTH_KEY}", "mock search result must not claim truth authority"))
    if _contains_boundary_term(result):
        violations.append(_violation(f"{prefix}.policy_boundary", "mock search result contains a disallowed boundary marker"))
    if _claims_evidence(result):
        violations.append(_violation(f"{prefix}.evidence_boundary", "mock search result must not claim Evidence status"))
    if _claims_direct_source(result):
        violations.append(_violation(f"{prefix}.source_boundary", "mock search result must not claim direct Source creation"))
    if _claims_claim_creation(result):
        violations.append(_violation(f"{prefix}.claim_boundary", "mock search result must not claim Claim creation"))
    if _claims_direct_bom(result):
        violations.append(_violation(f"{prefix}.bom_boundary", "mock search result must not claim BOM creation"))


def _fixture_payload_status(root: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    fixture_path = root / FIXTURE_PAYLOAD
    _add_check(checks, issues, "mock_search_fixture_exists", fixture_path.is_file(), FIXTURE_PAYLOAD)
    candidate_count = 0
    if fixture_path.is_file():
        try:
            payload = load_mock_search_results(root, FIXTURE_PAYLOAD)
            candidates = build_search_result_candidates(root, payload)
            candidate_count = len(candidates)
            _add_check(checks, issues, "mock_search_fixture_validates", True, FIXTURE_PAYLOAD)
        except WebSearchResultAdapterError as error:
            _add_check(checks, issues, "mock_search_fixture_validates", False, FIXTURE_PAYLOAD, str(error))
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "checks": checks,
        "blocking_issues": issues,
        "candidate_count": candidate_count,
    }


def _validate_search_result_packets(root: Path, packet_ids: Sequence[str]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    for packet_id in packet_ids:
        data = read_object(root, LIFECYCLE_STORE, packet_id)
        result = validate_web_source_candidate_packet(data)
        _add_check(checks, issues, f"packet_candidate_only:{packet_id}", result["passed"], f"stores/lifecycle/{packet_id}.json")
        if data.get("provider") != PROVIDER:
            _add_check(checks, issues, f"packet_provider:{packet_id}", False, f"stores/lifecycle/{packet_id}.json", "packet provider is not mock search adapter")
    if not packet_ids:
        checks.append(_check("no_mock_search_candidate_packets_required", True, "stores/lifecycle"))
    return {"checks": checks, "blocking_issues": issues, "passed": not issues}


def _check_no_live_search_runtime(root: Path) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    affected: list[str] = []
    scripts_dir = root / "scripts"
    if scripts_dir.exists():
        for path in sorted(scripts_dir.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            relative = path.relative_to(root).as_posix()
            text = _read_text(path)
            for marker, marker_kind in RUNTIME_MARKERS:
                if marker in text:
                    if _is_allowed_blocked_adapter_marker(relative, marker, marker_kind):
                        continue
                    affected.append(relative)
                    issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed for Step 45.", relative))
                    break
    checks.append(_check("no_live_search_runtime_markers", not affected, "scripts"))
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "checks": checks,
        "blocking_issues": issues,
        "affected_paths": sorted(set(affected)),
    }


def _count_adapter_created_objects(root: Path, store: str) -> int:
    try:
        object_ids = list_objects(root, store)
    except ObjectStoreError:
        return 0
    count = 0
    for object_id in object_ids:
        try:
            data = read_object(root, store, object_id)
        except Exception:
            continue
        if PROVIDER in json.dumps(data, sort_keys=True):
            count += 1
    return count


def _is_allowed_blocked_adapter_marker(relative: str, marker: str, marker_kind: str) -> bool:
    """Allow only the Step 49 command that returns a blocked result."""
    return (
        relative == "scripts/live_search_adapter.py"
        and marker == "live" + "-search"
        and marker_kind == "live search command marker"
    )


def _run_check(name: str, runner: Any) -> dict[str, Any]:
    try:
        report = runner()
    except Exception as error:
        return {"check_name": name, "status": "failed", "passed": False, "message": str(error), "details": {}}
    passed = bool(report.get("passed"))
    return {
        "check_name": name,
        "status": report.get("status", "passed" if passed else "failed"),
        "passed": passed,
        "message": "Check passed." if passed else "Check failed.",
        "details": {
            "blocking_issue_count": len(report.get("blocking_issues", [])),
            "warning_count": len(report.get("warnings", [])),
        },
    }


def _claims_evidence(value: Any) -> bool:
    if isinstance(value, Mapping):
        marker_keys = {"snippet_is_" + "evidence", "url_is_" + "evidence", "is_" + "evidence"}
        if any(value.get(key) is True for key in marker_keys):
            return True
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("snippet is evidence", "url is evidence", "search result is evidence", "result is evidence"))


def _claims_direct_source(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("create source directly", "direct source creation", "search result creates source", "source creation"))


def _claims_claim_creation(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("create claim", "claim creation", "search result creates claim"))


def _claims_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("create bom", "bom creation", "bom item", "search-to-bom", "search to bom"))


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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Search Result Adapter Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: mock search result adapter checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- live_search_enabled: {str(report['live_search_enabled']).lower()}",
        f"- network_access_allowed: {str(report['network_access_allowed']).lower()}",
        f"- mock_payload_count: {report['mock_payload_count']}",
        f"- search_result_candidate_count: {report['search_result_candidate_count']}",
        f"- web_source_candidate_packet_count: {report['web_source_candidate_packet_count']}",
        f"- source_object_created_count: {report['source_object_created_count']}",
        f"- evidence_created_count: {report['evidence_created_count']}",
        f"- claim_created_count: {report['claim_created_count']}",
        f"- bom_created_count: {report['bom_created_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Boundary Checks",
    ]
    for check in report["boundary_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Runtime Checks")
    for check in report["runtime_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue['path']})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str, message: str = "check failed") -> None:
    checks.append(_check(name, passed, path))
    if not passed:
        issues.append(_issue(name, message, path))


def _check(name: str, passed: bool, path: str) -> dict[str, Any]:
    return {"check_name": name, "status": "passed" if passed else "failed", "passed": bool(passed), "path": path}


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": path, "blocking": True}


def _violation(field: str, message: str) -> dict[str, Any]:
    return {"field": field, "message": message, "blocking": True}


def _validation_report(violations: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> dict[str, Any]:
    return {"passed": not violations, "violations": violations, "warnings": warnings}


def _resolve_input_file(root: Path, input_file: Path | str) -> Path:
    candidate = Path(input_file)
    if candidate.is_absolute():
        return candidate
    rooted = root / candidate
    if rooted.exists():
        return rooted
    return candidate


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _safe_object_id(value: Any) -> bool:
    return isinstance(value, str) and bool(value) and value not in {".", ".."} and "/" not in value and "\\" not in value and not value.startswith(".")


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebSearchResultAdapterError(f"{field_name} must be a safe local object id")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _next_audit_id(root: Path, object_id: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_object_id = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in object_id).strip("_") or "web_search"
    while True:
        audit_id = f"audit_{safe_object_id}_web_search_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert local mock search results into Web Source Candidate packets.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate-mock-results")
    validate_parser.add_argument("--root", default=".")
    validate_parser.add_argument("--input-file", required=True)

    create_parser = subparsers.add_parser("create-source-candidates")
    create_parser.add_argument("--root", default=".")
    create_parser.add_argument("--input-file", required=True)
    create_parser.add_argument("--packet-id")

    list_parser = subparsers.add_parser("list-candidate-packets")
    list_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("adapter-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "validate-mock-results":
            payload = load_mock_search_results(args.root, args.input_file)
            result: Any = validate_mock_search_results_payload(payload)
        elif args.command == "create-source-candidates":
            payload = load_mock_search_results(args.root, args.input_file)
            result = convert_search_results_to_web_source_candidate_packet(args.root, payload, packet_id=args.packet_id)
        elif args.command == "list-candidate-packets":
            result = {"status": "passed", "passed": True, "packets": list_search_result_candidate_packets(args.root)}
        else:
            result = run_web_search_result_adapter_check(args.root)
    except WebSearchResultAdapterError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

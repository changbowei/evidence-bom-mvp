"""Closure check for the mocked search-to-Web-Source-Candidate path.

Step 46 verifies that local mock search result metadata can produce only a
candidate-only Web Source Candidate packet. It does not perform live search,
fetch URLs, or create downstream knowledge objects.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.audit_replay import replay_audit
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.object_store import ObjectStoreError, read_object
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import run_web_fetch_adapter_check
from scripts.web_search_result_adapter import (
    FIXTURE_PAYLOAD,
    PROVIDER,
    WebSearchResultAdapterError,
    build_search_result_candidates,
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
    run_web_search_result_adapter_check,
    validate_mock_search_results_payload,
)
from scripts.web_source_candidate_intake import (
    INTAKE_STATUS,
    LIFECYCLE_OBJECT_TYPE,
    LIFECYCLE_STORE,
    WEB_CANDIDATE_OBJECT_TYPE,
    WEB_CANDIDATE_TYPE,
    validate_web_source_candidate_packet,
)
from scripts.web_v0_2_release_check import run_web_v0_2_release_check


FIXTURE_ID = "web_search_mock_001"
PACKET_ID = "web_source_candidate_packet_mock_search_001"
REPORT_JSON = "web_search_demo_closure_report.json"
REPORT_MD = "web_search_demo_closure_report.md"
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
DOWNSTREAM_STORES = ("source", "evidence", "claim", "bom", "conflict", "unknown_gap", "review")
MOCK_MARKERS = ("mock_search", FIXTURE_ID)


class WebSearchDemoClosureError(ValueError):
    """Raised when the mocked search demo closure cannot be written."""


def run_web_search_demo_closure(
    root: Path | str,
    *,
    include_baseline: bool = True,
    ensure_candidate_packet: bool = True,
) -> dict[str, Any]:
    """Run the Step 46 closure check and write the report."""
    root_path = Path(root)
    fixture = check_mock_search_fixture(root_path)
    adapter_report = check_search_result_adapter_report(root_path) if include_baseline else _skipped_adapter_report()
    packet = check_mock_search_to_candidate_packet(root_path, ensure_candidate_packet=ensure_candidate_packet)
    candidate_boundary = check_candidate_only_boundaries(root_path)
    downstream = check_no_downstream_knowledge_objects(root_path)
    runtime = check_search_runtime_disabled(root_path)
    baseline = check_web_v0_2_baseline(root_path, include_baseline=include_baseline)

    blocking_issues: list[dict[str, Any]] = []
    for group in (fixture, adapter_report, packet, candidate_boundary, downstream, runtime, baseline):
        blocking_issues.extend(dict(issue) for issue in group.get("blocking_issues", []))

    payload = fixture.get("payload", {})
    packet_data = packet.get("packet", {})
    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "fixture_id": FIXTURE_ID,
        "search_payload_checks": fixture["checks"],
        "candidate_packet_checks": packet["checks"] + candidate_boundary["checks"],
        "downstream_object_checks": downstream["checks"],
        "runtime_disabled_checks": runtime["checks"],
        "baseline_checks": baseline["checks"],
        "created_candidate_packet": bool(packet.get("created_candidate_packet")),
        "candidate_packet_id": PACKET_ID,
        "search_result_candidate_count": int(fixture.get("search_result_candidate_count", 0)),
        "web_source_candidate_count": len(packet_data.get("candidates", [])) if isinstance(packet_data.get("candidates"), list) else 0,
        "source_object_created_count": int(downstream["counts"].get("source", 0)),
        "evidence_created_count": int(downstream["counts"].get("evidence", 0)),
        "claim_created_count": int(downstream["counts"].get("claim", 0)),
        "bom_created_count": int(downstream["counts"].get("bom", 0)),
        "warnings": list(fixture.get("warnings", [])) + list(adapter_report.get("warnings", [])),
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 46 verifies local mock search result metadata only.",
            "Search Result Candidates, snippets, and URLs are not Evidence.",
            "The only permitted object output is a Web Source Candidate packet under stores/lifecycle.",
            "Source registration, cache/provenance, qualification, candidate extraction, review, conversion, Claim qualification, and BOM integration remain separate.",
        ],
        "next_recommended_step": "Codex Step 47 - Search Result Adapter Release Check or Disabled-by-default Live Search Planning",
    }
    return write_web_search_demo_closure_report(root_path, report)


def check_mock_search_fixture(root: Path | str) -> dict[str, Any]:
    """Validate the local mock search fixture and build Search Result Candidates."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    fixture_path = root_path / FIXTURE_PAYLOAD
    _add_check(checks, issues, "mock_search_payload_exists", fixture_path.is_file(), FIXTURE_PAYLOAD)
    payload: dict[str, Any] = {}
    candidate_count = 0
    if fixture_path.is_file():
        try:
            payload = load_mock_search_results(root_path, FIXTURE_PAYLOAD)
            validation = validate_mock_search_results_payload(payload)
            candidates = build_search_result_candidates(root_path, payload)
            candidate_count = len(candidates)
            _add_check(checks, issues, "payload_object_type", payload.get("object_type") == "Mock Search Result Payload", FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_live_search_false", payload.get("live_search") is False, FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_network_access_false", payload.get("network_access") is False, FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_search_query_present", _has_text(payload.get("search_query")), FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_target_context_present", _has_text(payload.get("target_device_context")), FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_results_non_empty", bool(payload.get("results")), FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_adapter_validation", validation["passed"], FIXTURE_PAYLOAD)
            for index, result in enumerate(_as_list(payload.get("results")), start=1):
                prefix = f"{FIXTURE_PAYLOAD}:results[{index}]"
                _add_check(checks, issues, f"result_title_present:{index}", _has_text(result.get("result_title")), prefix)
                _add_check(checks, issues, f"result_url_present:{index}", _has_text(result.get("result_url")), prefix)
                _add_check(checks, issues, f"result_snippet_present:{index}", _has_text(result.get("result_snippet")), prefix)
                _add_check(checks, issues, f"result_not_evidence:{index}", not _claims_evidence(result), prefix)
                _add_check(checks, issues, f"snippet_not_evidence:{index}", result.get("snippet_is_" + "evidence") is not True, prefix)
                _add_check(checks, issues, f"url_not_evidence:{index}", result.get("url_is_" + "evidence") is not True, prefix)
            _add_check(checks, issues, "search_result_candidates_built", candidate_count > 0, FIXTURE_PAYLOAD)
        except WebSearchResultAdapterError as error:
            _add_check(checks, issues, "mock_payload_adapter_validation", False, FIXTURE_PAYLOAD, str(error))
        except Exception as error:  # pragma: no cover - defensive report path.
            _add_check(checks, issues, "mock_payload_unexpected_error", False, FIXTURE_PAYLOAD, str(error))
    return _group(
        "search_payload_checks",
        checks,
        issues,
        {
            "warnings": warnings,
            "payload": payload,
            "search_result_candidate_count": candidate_count,
        },
    )


def check_search_result_adapter_report(root: Path | str) -> dict[str, Any]:
    """Run the Step 45 adapter report check and preserve disabled runtime state."""
    report = _run_check_report("web_search_result_adapter_check", lambda: run_web_search_result_adapter_check(root))
    checks = [report]
    issues = []
    if not report["passed"]:
        issues.append(_issue("web_search_result_adapter_check", "adapter check failed", "views/web_search_result_adapter_report.json"))
    return _group("adapter_report_checks", checks, issues, {"warnings": []})


def check_mock_search_to_candidate_packet(
    root: Path | str,
    *,
    ensure_candidate_packet: bool = True,
) -> dict[str, Any]:
    """Ensure and validate the deterministic mock-search Web Source Candidate packet."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    created = False
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{PACKET_ID}.json"
    if not packet_path.exists() and ensure_candidate_packet:
        try:
            payload = load_mock_search_results(root_path, FIXTURE_PAYLOAD)
            convert_search_results_to_web_source_candidate_packet(root_path, payload, packet_id=PACKET_ID)
            created = True
        except WebSearchResultAdapterError as error:
            _add_check(checks, issues, "candidate_packet_created_when_missing", False, packet_path.as_posix(), str(error))

    _add_check(checks, issues, "candidate_packet_exists", packet_path.is_file(), f"stores/lifecycle/{PACKET_ID}.json")
    packet = _read_json(packet_path)
    if packet:
        validation = validate_web_source_candidate_packet(packet)
        candidates = packet.get("candidates") if isinstance(packet.get("candidates"), list) else []
        _add_check(checks, issues, "candidate_packet_type", packet.get("object_type") == LIFECYCLE_OBJECT_TYPE, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_candidate_type", packet.get("candidate_type") == WEB_CANDIDATE_TYPE, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_provider", packet.get("provider") == PROVIDER, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_status", packet.get("status") == INTAKE_STATUS, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_validator_passed", validation["passed"], packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_truth", packet.get(TRUTH_KEY) is not True and not _claims_truth_authority(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_evidence", not _claims_evidence(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_claim_creation", not _claims_claim_creation(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_bom_creation", not _claims_direct_bom(packet), packet_path.as_posix())
        for index, candidate in enumerate(candidates, start=1):
            prefix = f"stores/lifecycle/{PACKET_ID}.json:candidates[{index}]"
            _add_check(checks, issues, f"candidate_object_type:{index}", candidate.get("candidate_object_type") == WEB_CANDIDATE_OBJECT_TYPE, prefix)
            _add_check(checks, issues, f"candidate_qualification_required:{index}", candidate.get("qualification_required") is True, prefix)
            _add_check(checks, issues, f"candidate_cache_required:{index}", candidate.get("cache_required") is True, prefix)
            _add_check(checks, issues, f"candidate_audit_required:{index}", candidate.get("audit_required") is True, prefix)
    return _group(
        "candidate_packet_checks",
        checks,
        issues,
        {"packet": packet, "created_candidate_packet": created},
    )


def check_candidate_only_boundaries(root: Path | str) -> dict[str, Any]:
    """Verify candidate packet content does not cross boundaries."""
    packet_path = Path(root) / "stores" / LIFECYCLE_STORE / f"{PACKET_ID}.json"
    packet = _read_json(packet_path)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    _add_check(checks, issues, "packet_contains_no_boundary_terms", not _contains_boundary_term(packet), packet_path.as_posix())
    _add_check(checks, issues, "packet_not_source_object", packet.get("object_type") != "Source", packet_path.as_posix())
    _add_check(checks, issues, "packet_not_evidence_object", packet.get("object_type") != "Evidence", packet_path.as_posix())
    _add_check(checks, issues, "packet_not_claim_object", packet.get("object_type") != "Claim", packet_path.as_posix())
    _add_check(checks, issues, "packet_not_bom_object", packet.get("object_type") != "BOM Item", packet_path.as_posix())
    _add_check(checks, issues, "packet_no_downstream_creation_claim", not (_claims_direct_source(packet) or _claims_claim_creation(packet) or _claims_direct_bom(packet)), packet_path.as_posix())
    return _group("candidate_only_boundary_checks", checks, issues)


def check_no_downstream_knowledge_objects(root: Path | str) -> dict[str, Any]:
    """Verify mock search markers did not create downstream knowledge objects."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    counts = {store: 0 for store in DOWNSTREAM_STORES}
    hits: list[str] = []
    for store in DOWNSTREAM_STORES:
        store_dir = root_path / "stores" / store
        store_hits = []
        if store_dir.exists():
            for path in sorted(store_dir.glob("*.json")):
                text = _read_text(path)
                relative = path.relative_to(root_path).as_posix()
                if any(marker in path.name or marker in text for marker in MOCK_MARKERS):
                    store_hits.append(relative)
        counts[store] = len(store_hits)
        hits.extend(store_hits)
        _add_check(checks, issues, f"no_mock_search_objects_in_{store}", not store_hits, f"stores/{store}")
    return _group(
        "downstream_object_checks",
        checks,
        issues,
        {"counts": counts, "affected_paths": hits},
    )


def check_search_runtime_disabled(root: Path | str) -> dict[str, Any]:
    """Verify no live search/runtime/API-key path exists."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    affected: list[str] = []
    for path in _iter_script_files(root_path):
        text = _read_text(path)
        relative = path.relative_to(root_path).as_posix()
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                if _is_allowed_blocked_adapter_marker(relative, marker, marker_kind):
                    continue
                affected.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed for mocked search closure.", relative))
                break
    adapter_report = _read_json(root_path / "views" / "web_search_result_adapter_report.json")
    _add_check(checks, issues, "live_search_enabled_false", adapter_report.get("live_search_enabled") is False, "views/web_search_result_adapter_report.json")
    _add_check(checks, issues, "network_access_allowed_false", adapter_report.get("network_access_allowed") is False, "views/web_search_result_adapter_report.json")
    _add_check(checks, issues, "no_live_search_runtime_markers", not affected, "scripts")
    return _group("runtime_disabled_checks", checks, issues, {"affected_paths": sorted(set(affected))})


def check_web_v0_2_baseline(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Run core baseline checks expected by Step 46."""
    root_path = Path(root)
    if not include_baseline:
        return _group(
            "baseline_checks",
            [_check("baseline_checks_skipped", True, "include_baseline=false")],
            [],
        )
    checks = [
        _run_check_report("policy_validator", lambda: scan_forbidden_patterns(root_path)),
        _run_check_report("validation_runner", lambda: run_validators(root_path)),
        _run_check_report("check_profiles_fast", lambda: run_fast_checks(root_path)),
        _run_check_report("check_profiles_web", lambda: run_web_checks(root_path)),
        _run_check_report("check_profiles_acceptance", lambda: run_acceptance_checks(root_path)),
        _run_check_report("web_search_result_adapter_check", lambda: run_web_search_result_adapter_check(root_path)),
        _run_check_report("web_fetch_adapter_check", lambda: run_web_fetch_adapter_check(root_path)),
        _run_check_report("web_v0_2_release_check", lambda: run_web_v0_2_release_check(root_path, include_baseline=include_baseline)),
    ]
    if include_baseline:
        checks.append(_run_check_report("audit_replay", lambda: replay_audit(root_path)))
    return _group_from_checks("baseline_checks", checks)


def _skipped_adapter_report() -> dict[str, Any]:
    return _group(
        "adapter_report_checks",
        [_check("web_search_result_adapter_check_skipped", True, "include_baseline=false")],
        [],
        {"warnings": []},
    )


def write_web_search_demo_closure_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write closure report files and append one Audit Event."""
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
                "audited_object": "web_search_demo_closure_report",
                "audited_object_type": "Web Search Demo Closure Report",
                "event": "web_search_demo_closure_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "candidate_packet_id": report_data["candidate_packet_id"],
                    "created_candidate_packet": report_data["created_candidate_packet"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_search_demo_closure",
                "reason": "Mocked search-to-source-candidate closure was checked without live search or downstream object creation.",
                "ordering_information": ordering,
                "component": "web_search_demo_closure",
            },
        )
    except AuditRecorderError as error:
        raise WebSearchDemoClosureError(str(error)) from error
    return report_data


def _run_check_report(name: str, runner: Callable[[], Mapping[str, Any]]) -> dict[str, Any]:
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


def _group_from_checks(name: str, checks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    issues = [
        _issue(str(check["check_name"]), "baseline check failed", str(check.get("path", "")))
        for check in checks
        if not check.get("passed")
    ]
    return _group(name, checks, issues)


def _group(
    name: str,
    checks: Sequence[Mapping[str, Any]],
    issues: Sequence[Mapping[str, Any]],
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    passed = not issues
    group: dict[str, Any] = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "check_group": name,
        "checks": [dict(check) for check in checks],
        "blocking_issues": [dict(issue) for issue in issues],
    }
    if extra:
        group.update(extra)
    return group


def _add_check(checks: list[dict[str, Any]], issues: list[dict[str, Any]], name: str, passed: bool, path: str, message: str = "check failed") -> None:
    checks.append(_check(name, passed, path, message))
    if not passed:
        issues.append(_issue(name, message, path))


def _check(name: str, passed: bool, path: str, failure_message: str = "check failed") -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else failure_message,
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": path, "blocking": True}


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


def _claims_truth_authority(value: Any) -> bool:
    if isinstance(value, Mapping) and value.get(TRUTH_KEY) is True:
        return True
    return TRUTH_KEY + ": true" in json.dumps(value, sort_keys=True).lower()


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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Search Demo Closure Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: mocked search demo closure",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- fixture_id: {report['fixture_id']}",
        f"- candidate_packet_id: {report['candidate_packet_id']}",
        f"- created_candidate_packet: {str(report['created_candidate_packet']).lower()}",
        f"- search_result_candidate_count: {report['search_result_candidate_count']}",
        f"- web_source_candidate_count: {report['web_source_candidate_count']}",
        f"- source_object_created_count: {report['source_object_created_count']}",
        f"- evidence_created_count: {report['evidence_created_count']}",
        f"- claim_created_count: {report['claim_created_count']}",
        f"- bom_created_count: {report['bom_created_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Search Payload Checks",
    ]
    for check in report["search_payload_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Candidate Packet Checks")
    for check in report["candidate_packet_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Downstream Object Checks")
    for check in report["downstream_object_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Runtime Disabled Checks")
    for check in report["runtime_disabled_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Baseline Checks")
    for check in report["baseline_checks"]:
        lines.append(f"- {check['check_name']}: {check['status']}")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue['path']})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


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


def _is_allowed_blocked_adapter_marker(relative: str, marker: str, marker_kind: str) -> bool:
    """Allow only the Step 49 command that returns a blocked result."""
    return (
        relative == "scripts/live_search_adapter.py"
        and marker == "live" + "-search"
        and marker_kind == "live search command marker"
    )


def _iter_script_files(root: Path) -> list[Path]:
    scripts_dir = root / "scripts"
    if not scripts_dir.exists():
        return []
    return [path for path in sorted(scripts_dir.rglob("*.py")) if path.is_file() and "__pycache__" not in path.parts]


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_search_demo_closure_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run mocked search-to-source-candidate closure checks.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    result = run_web_search_demo_closure(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

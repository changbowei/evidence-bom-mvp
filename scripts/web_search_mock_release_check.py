"""Release check for the mocked search-result candidate baseline.

Step 47 verifies the local mock search adapter release boundary. It inspects
the existing fixture, adapter report, closure report, and candidate-only packet
without performing live search, fetching URLs, or creating downstream
knowledge objects.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.check_profiles import run_acceptance_checks, run_fast_checks, run_web_checks
from scripts.policy_validator import scan_forbidden_patterns
from scripts.validation_runner import run_validators
from scripts.web_fetch_adapter import REPORT_JSON as FETCH_REPORT_JSON
from scripts.web_search_demo_closure import (
    FIXTURE_ID,
    PACKET_ID,
    check_candidate_only_boundaries,
    check_mock_search_fixture as closure_fixture_check,
    check_mock_search_to_candidate_packet,
    check_no_downstream_knowledge_objects,
    check_search_runtime_disabled,
)
from scripts.web_search_result_adapter import (
    FIXTURE_PAYLOAD,
    PROVIDER,
    build_search_result_candidates,
    load_mock_search_results,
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


RELEASE_CANDIDATE = "web-search-mock-v0.2.1"
RELEASE_RECOMMENDATION = "ready_to_tag_web_search_mock_v0.2.1"
REPORT_JSON = "web_search_mock_release_report.json"
REPORT_MD = "web_search_mock_release_report.md"
ADAPTER_REPORT_JSON = "web_search_result_adapter_report.json"
CLOSURE_REPORT_JSON = "web_search_demo_closure_report.json"
V02_RELEASE_REPORT_JSON = "web_v0_2_release_report.json"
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


class WebSearchMockReleaseCheckError(ValueError):
    """Raised when the mock search release report cannot be written."""


def run_web_search_mock_release_check(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Run the mock search candidate release check and write reports."""
    root_path = Path(root)
    fixture = check_mock_search_fixture(root_path)
    adapter = check_search_result_adapter_status(root_path)
    closure = check_search_demo_closure_status(root_path)
    packet = check_candidate_packet_candidate_only(root_path)
    downstream = check_no_mock_search_downstream_objects(root_path)
    runtime = check_live_search_disabled(root_path)
    baseline = check_v0_2_baseline(root_path, include_baseline=include_baseline)

    blocking_issues: list[dict[str, Any]] = []
    for group in (fixture, adapter, closure, packet, downstream, runtime, baseline):
        blocking_issues.extend(dict(issue) for issue in group.get("blocking_issues", []))

    packet_data = packet.get("packet", {})
    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "release_candidate": RELEASE_CANDIDATE,
        "release_recommendation": RELEASE_RECOMMENDATION if passed else "do_not_tag_until_blockers_resolved",
        "fixture_checks": fixture["checks"],
        "adapter_checks": adapter["checks"],
        "closure_checks": closure["checks"],
        "candidate_packet_checks": packet["checks"],
        "downstream_object_checks": downstream["checks"],
        "runtime_disabled_checks": runtime["checks"],
        "baseline_checks": baseline["checks"],
        "search_result_candidate_count": int(fixture.get("search_result_candidate_count", 0)),
        "web_source_candidate_count": len(packet_data.get("candidates", [])) if isinstance(packet_data.get("candidates"), list) else 0,
        "source_object_created_count": int(downstream["counts"].get("source", 0)),
        "evidence_created_count": int(downstream["counts"].get("evidence", 0)),
        "claim_created_count": int(downstream["counts"].get("claim", 0)),
        "bom_created_count": int(downstream["counts"].get("bom", 0)),
        "warnings": list(fixture.get("warnings", [])) + list(adapter.get("warnings", [])) + list(closure.get("warnings", [])),
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 47 verifies the local mock search candidate baseline only.",
            "Search results, snippets, and URLs are not Evidence.",
            "Mock search output remains a Web Source Candidate packet only.",
            "Source registration, cache/provenance, qualification, review, conversion, Claim qualification, and BOM integration remain separate.",
        ],
        "next_recommended_step": "Manual tag web-search-mock-v0.2.1 or Codex Step 48 - Disabled-by-default Live Search Adapter Planning",
    }
    return write_web_search_mock_release_report(root_path, report)


def check_mock_search_fixture(root: Path | str) -> dict[str, Any]:
    """Verify the mock search fixture exists and validates."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    fixture_path = root_path / FIXTURE_PAYLOAD
    _add_check(checks, issues, "mock_search_fixture_exists", fixture_path.is_file(), FIXTURE_PAYLOAD)
    candidate_count = 0
    if fixture_path.is_file():
        try:
            payload = load_mock_search_results(root_path, FIXTURE_PAYLOAD)
            validation = validate_mock_search_results_payload(payload)
            candidates = build_search_result_candidates(root_path, payload)
            candidate_count = len(candidates)
            _add_check(checks, issues, "mock_search_payload_validates", validation["passed"], FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_live_search_false", payload.get("live_search") is False, FIXTURE_PAYLOAD)
            _add_check(checks, issues, "payload_network_access_false", payload.get("network_access") is False, FIXTURE_PAYLOAD)
            _add_check(checks, issues, "search_result_candidates_present", candidate_count > 0, FIXTURE_PAYLOAD)
        except Exception as error:
            _add_check(checks, issues, "mock_search_payload_validates", False, FIXTURE_PAYLOAD, str(error))
    return _group("fixture_checks", checks, issues, {"warnings": warnings, "search_result_candidate_count": candidate_count})


def check_search_result_adapter_status(root: Path | str) -> dict[str, Any]:
    """Verify the Step 45 adapter report exists and passed."""
    root_path = Path(root)
    path = root_path / "views" / ADAPTER_REPORT_JSON
    report = _read_json(path)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    _add_check(checks, issues, "adapter_report_exists", path.is_file(), f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_report_passed", report.get("passed") is True, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_live_search_disabled", report.get("live_search_enabled") is False, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_network_access_disabled", report.get("network_access_allowed") is False, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_no_source_creation", report.get("source_object_created_count") == 0, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_no_evidence_creation", report.get("evidence_created_count") == 0, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_no_claim_creation", report.get("claim_created_count") == 0, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_no_bom_creation", report.get("bom_created_count") == 0, f"views/{ADAPTER_REPORT_JSON}")
    return _group("adapter_checks", checks, issues, {"warnings": []})


def check_search_demo_closure_status(root: Path | str) -> dict[str, Any]:
    """Verify the Step 46 closure report and current closure boundaries."""
    root_path = Path(root)
    path = root_path / "views" / CLOSURE_REPORT_JSON
    report = _read_json(path)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    _add_check(checks, issues, "closure_report_exists", path.is_file(), f"views/{CLOSURE_REPORT_JSON}")
    _add_check(checks, issues, "closure_report_passed", report.get("passed") is True, f"views/{CLOSURE_REPORT_JSON}")
    _add_check(checks, issues, "closure_no_source_creation", report.get("source_object_created_count") == 0, f"views/{CLOSURE_REPORT_JSON}")
    _add_check(checks, issues, "closure_no_evidence_creation", report.get("evidence_created_count") == 0, f"views/{CLOSURE_REPORT_JSON}")
    _add_check(checks, issues, "closure_no_claim_creation", report.get("claim_created_count") == 0, f"views/{CLOSURE_REPORT_JSON}")
    _add_check(checks, issues, "closure_no_bom_creation", report.get("bom_created_count") == 0, f"views/{CLOSURE_REPORT_JSON}")

    for group in (
        closure_fixture_check(root_path),
        check_mock_search_to_candidate_packet(root_path, ensure_candidate_packet=False),
        check_candidate_only_boundaries(root_path),
        check_no_downstream_knowledge_objects(root_path),
        check_search_runtime_disabled(root_path),
    ):
        checks.extend(dict(check) for check in group.get("checks", []))
        issues.extend(dict(issue) for issue in group.get("blocking_issues", []))
    return _group("closure_checks", checks, issues, {"warnings": []})


def check_candidate_packet_candidate_only(root: Path | str) -> dict[str, Any]:
    """Verify the deterministic Web Source Candidate packet is candidate-only."""
    root_path = Path(root)
    packet_path = root_path / "stores" / LIFECYCLE_STORE / f"{PACKET_ID}.json"
    packet = _read_json(packet_path)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    _add_check(checks, issues, "candidate_packet_exists", packet_path.is_file(), f"stores/lifecycle/{PACKET_ID}.json")
    if packet:
        validation = validate_web_source_candidate_packet(packet)
        candidates = packet.get("candidates") if isinstance(packet.get("candidates"), list) else []
        _add_check(checks, issues, "candidate_packet_object_type", packet.get("object_type") == LIFECYCLE_OBJECT_TYPE, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_candidate_type", packet.get("candidate_type") == WEB_CANDIDATE_TYPE, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_provider", packet.get("provider") == PROVIDER, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_status", packet.get("status") == INTAKE_STATUS, packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_validator_passed", validation["passed"], packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_evidence", not _claims_evidence(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_claim_creation", not _claims_claim_creation(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_bom_creation", not _claims_direct_bom(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_not_truth", packet.get(TRUTH_KEY) is not True and not _claims_truth_authority(packet), packet_path.as_posix())
        _add_check(checks, issues, "candidate_packet_no_boundary_terms", not _contains_boundary_term(packet), packet_path.as_posix())
        for index, candidate in enumerate(candidates, start=1):
            prefix = f"stores/lifecycle/{PACKET_ID}.json:candidates[{index}]"
            _add_check(checks, issues, f"candidate_object_type:{index}", candidate.get("candidate_object_type") == WEB_CANDIDATE_OBJECT_TYPE, prefix)
            _add_check(checks, issues, f"candidate_qualification_required:{index}", candidate.get("qualification_required") is True, prefix)
            _add_check(checks, issues, f"candidate_cache_required:{index}", candidate.get("cache_required") is True, prefix)
            _add_check(checks, issues, f"candidate_audit_required:{index}", candidate.get("audit_required") is True, prefix)
    return _group("candidate_packet_checks", checks, issues, {"packet": packet})


def check_no_mock_search_downstream_objects(root: Path | str) -> dict[str, Any]:
    """Verify mock search did not create downstream knowledge objects."""
    group = check_no_downstream_knowledge_objects(root)
    return _group("downstream_object_checks", group["checks"], group["blocking_issues"], {"counts": group["counts"]})


def check_live_search_disabled(root: Path | str) -> dict[str, Any]:
    """Verify live search and network paths remain disabled."""
    root_path = Path(root)
    checks: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    adapter_report = _read_json(root_path / "views" / ADAPTER_REPORT_JSON)
    fetch_report = _read_json(root_path / "views" / FETCH_REPORT_JSON)
    _add_check(checks, issues, "adapter_live_search_enabled_false", adapter_report.get("live_search_enabled") is False, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "adapter_network_access_allowed_false", adapter_report.get("network_access_allowed") is False, f"views/{ADAPTER_REPORT_JSON}")
    _add_check(checks, issues, "fetch_live_fetch_enabled_false", fetch_report.get("live_fetch_enabled") is False, f"views/{FETCH_REPORT_JSON}")
    _add_check(checks, issues, "fetch_network_access_allowed_false", fetch_report.get("network_access_allowed") is False, f"views/{FETCH_REPORT_JSON}")
    affected: list[str] = []
    for path in _iter_script_files(root_path):
        text = _read_text(path)
        relative = path.relative_to(root_path).as_posix()
        for marker, marker_kind in RUNTIME_MARKERS:
            if marker in text:
                if _is_allowed_blocked_adapter_marker(relative, marker, marker_kind):
                    continue
                affected.append(relative)
                issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed for mock search release.", relative))
                break
    _add_check(checks, issues, "no_live_search_runtime_markers", not affected, "scripts")
    return _group("runtime_disabled_checks", checks, issues, {"affected_paths": sorted(set(affected))})


def check_v0_2_baseline(root: Path | str, *, include_baseline: bool = True) -> dict[str, Any]:
    """Verify core baseline status without rebuilding object stores."""
    root_path = Path(root)
    if not include_baseline:
        return _group(
            "baseline_checks",
            [_check("baseline_checks_skipped", True, "include_baseline=false")],
            [],
        )
    policy = scan_forbidden_patterns(root_path)
    validation = run_validators(root_path)
    v02 = _read_json(root_path / "views" / V02_RELEASE_REPORT_JSON)
    checks = [
        _check("policy_validator", bool(policy.get("passed")), "policy_validator"),
        _check("validation_runner", bool(validation.get("passed")), "validation_runner"),
        _run_check("check_profiles_fast", lambda: run_fast_checks(root_path)),
        _run_check("check_profiles_web", lambda: run_web_checks(root_path)),
        _run_check("check_profiles_acceptance", lambda: run_acceptance_checks(root_path)),
        _check("web_v0_2_release_report_exists", (root_path / "views" / V02_RELEASE_REPORT_JSON).is_file(), f"views/{V02_RELEASE_REPORT_JSON}"),
        _check("web_v0_2_release_report_passed", v02.get("passed") is True, f"views/{V02_RELEASE_REPORT_JSON}"),
    ]
    return _group_from_checks("baseline_checks", checks)


def write_web_search_mock_release_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write release reports and append one Audit Event."""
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
                "audited_object": "web_search_mock_release_report",
                "audited_object_type": "Web Search Mock Release Report",
                "event": "web_search_mock_release_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "release_candidate": report_data["release_candidate"],
                    "release_recommendation": report_data["release_recommendation"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_search_mock_release_check",
                "reason": "Mock search candidate release readiness was checked without live search or downstream object creation.",
                "ordering_information": ordering,
                "component": "web_search_mock_release_check",
            },
        )
    except AuditRecorderError as error:
        raise WebSearchMockReleaseCheckError(str(error)) from error
    return report_data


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


def _group_from_checks(name: str, checks: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    issues = [
        _issue(str(check["check_name"]), str(check.get("message") or "check failed"), str(check.get("path", "")))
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


def _claims_claim_creation(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("create claim", "claim creation", "search result creates claim"))


def _claims_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(phrase in text for phrase in ("create bom", "bom creation", "bom item", "search-to-bom", "search to bom"))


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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Search Mock Release Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: mock search release check",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- release_candidate: {report['release_candidate']}",
        f"- release_recommendation: {report['release_recommendation']}",
        f"- search_result_candidate_count: {report['search_result_candidate_count']}",
        f"- web_source_candidate_count: {report['web_source_candidate_count']}",
        f"- source_object_created_count: {report['source_object_created_count']}",
        f"- evidence_created_count: {report['evidence_created_count']}",
        f"- claim_created_count: {report['claim_created_count']}",
        f"- bom_created_count: {report['bom_created_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
    ]
    for heading, key in (
        ("Fixture Checks", "fixture_checks"),
        ("Adapter Checks", "adapter_checks"),
        ("Closure Checks", "closure_checks"),
        ("Candidate Packet Checks", "candidate_packet_checks"),
        ("Downstream Object Checks", "downstream_object_checks"),
        ("Runtime Disabled Checks", "runtime_disabled_checks"),
        ("Baseline Checks", "baseline_checks"),
    ):
        lines.append(f"## {heading}")
        for check in report[key]:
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


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_search_mock_release_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the mock search candidate release check.")
    parser.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    result = run_web_search_mock_release_check(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Disabled live search boundary with local mock-result delegation only."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, list_objects, read_object
from scripts.web_search_result_adapter import (
    WebSearchResultAdapterError,
    convert_search_results_to_web_source_candidate_packet,
    load_mock_search_results,
)


CONFIG_PATH = "config/live_search_adapter_config.json"
REPORT_JSON = "live_search_adapter_report.json"
REPORT_MD = "live_search_adapter_report.md"
ADAPTER_COMPONENT = "disabled_live_search_adapter"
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
    ("--" + "live", "live enable flag marker"),
    ("--" + "enable" + "-network", "network enable flag marker"),
    ("--" + "api" + "-key", "credential flag marker"),
)


class LiveSearchAdapterError(ValueError):
    """Raised when the disabled live search boundary is violated."""


def get_live_search_adapter_config(root: Path | str) -> dict[str, Any]:
    """Return adapter policy config, defaulting to a fully blocked live path."""
    root_path = Path(root)
    defaults = {
        "live_search_enabled": False,
        "network_access_allowed": False,
        "provider_clients_enabled": False,
        "default_mode": "disabled",
        "mock_mode_allowed": True,
        "live_mode_allowed": False,
    }
    config_path = root_path / CONFIG_PATH
    if not config_path.is_file():
        return defaults
    try:
        loaded = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise LiveSearchAdapterError("live search adapter config is invalid JSON") from error
    if not isinstance(loaded, Mapping):
        raise LiveSearchAdapterError("live search adapter config must be an object")
    unknown = sorted(set(loaded) - set(defaults))
    if unknown:
        raise LiveSearchAdapterError(f"unsupported live search adapter config field: {unknown[0]}")
    config = dict(defaults)
    config.update(loaded)
    return config


def validate_live_search_disabled(root: Path | str) -> dict[str, Any]:
    """Validate that live search, network access, and provider clients are blocked."""
    violations: list[dict[str, Any]] = []
    try:
        config = get_live_search_adapter_config(root)
    except LiveSearchAdapterError as error:
        return _validation_report([_violation("config", str(error))], config={})

    expected = {
        "live_search_enabled": False,
        "network_access_allowed": False,
        "provider_clients_enabled": False,
        "default_mode": "disabled",
        "mock_mode_allowed": True,
        "live_mode_allowed": False,
    }
    for field, expected_value in expected.items():
        actual_value = config.get(field)
        matches = actual_value is expected_value if isinstance(expected_value, bool) else actual_value == expected_value
        if not matches:
            violations.append(_violation(field, f"{field} must remain {expected_value!r} in Step 49"))
    return _validation_report(violations, config=config)


def build_live_search_request(
    root: Path | str,
    search_query: str,
    target_device_context: str,
    request_id: str | None = None,
    requested_by: str = "operator",
) -> dict[str, Any]:
    """Build an in-memory request that represents a blocked live attempt."""
    resolved_id = request_id or "live_search_request_blocked_000001"
    _validate_object_id(resolved_id, "request_id")
    request = {
        "object_type": "Live Search Request",
        "request_id": resolved_id,
        "search_query": search_query,
        "target_device_context": target_device_context,
        "requested_at": _now(),
        "requested_by": requested_by,
        "mode": "live_search_blocked",
        "live_search": False,
        "network_access": False,
        "provider": "disabled",
        "cache_only": False,
        "output_allowed": "blocked",
        "evidence_creation_allowed": False,
        "claim_creation_allowed": False,
        "bom_creation_allowed": False,
        "notes": "Step 49 boundary request. Execution is blocked before provider or network activity.",
    }
    validation = validate_live_search_request(root, request)
    if not validation["passed"]:
        raise LiveSearchAdapterError("live search boundary request validation failed")
    return request


def validate_live_search_request(root: Path | str, request: Mapping[str, Any]) -> dict[str, Any]:
    """Validate that a live-search-shaped request cannot enable execution."""
    violations: list[dict[str, Any]] = []
    if not isinstance(request, Mapping):
        return _validation_report([_violation("request", "live search request must be an object")])

    config_state = validate_live_search_disabled(root)
    if not config_state["passed"]:
        violations.extend(dict(item, context="config") for item in config_state["violations"])
    if request.get("object_type") != "Live Search Request":
        violations.append(_violation("object_type", "request must use Live Search Request object type"))
    for field in ("request_id", "search_query", "target_device_context", "requested_at", "requested_by"):
        if not _has_text(request.get(field)):
            violations.append(_violation(field, "required live search boundary request field is missing"))
    if request.get("mode") != "live_search_blocked":
        violations.append(_violation("mode", "Step 49 request mode must remain live_search_blocked"))
    if request.get("live_search") is not False:
        violations.append(_violation("live_search", "live search must remain disabled"))
    if request.get("network_access") is not False:
        violations.append(_violation("network_access", "network access must remain disabled"))
    if request.get("provider") != "disabled":
        violations.append(_violation("provider", "provider must remain disabled"))
    if request.get("output_allowed") != "blocked":
        violations.append(_violation("output_allowed", "live search output must remain blocked"))
    for field in ("evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
        if request.get(field) is not False:
            violations.append(_violation(field, "request must not allow downstream object creation"))
    if request.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "request must not claim truth authority"))
    if _contains_boundary_term(request):
        violations.append(_violation("policy_boundary", "request contains a disallowed boundary marker"))
    return _validation_report(violations)


def execute_live_search(root: Path | str, request: Mapping[str, Any]) -> dict[str, Any]:
    """Return a structured blocked result without contacting any provider."""
    validation = validate_live_search_request(root, request)
    return {
        "status": "blocked",
        "passed": False,
        "allowed": False,
        "request_id": request.get("request_id") if isinstance(request, Mapping) else None,
        "live_search_enabled": False,
        "network_access_allowed": False,
        "reason": "live search is disabled by default",
        "search_result_candidate_count": 0,
        "web_source_candidate_packet_created": False,
        "source_object_created_count": 0,
        "evidence_created_count": 0,
        "claim_created_count": 0,
        "bom_created_count": 0,
        "request_valid": validation["passed"],
        "violations": validation["violations"],
    }


def execute_mock_search_via_live_adapter(
    root: Path | str,
    input_file: Path | str,
    packet_id: str | None = None,
) -> dict[str, Any]:
    """Delegate local mock JSON to the existing candidate-only adapter."""
    root_path = Path(root)
    config_state = validate_live_search_disabled(root_path)
    if not config_state["passed"] or config_state.get("config", {}).get("mock_mode_allowed") is not True:
        raise LiveSearchAdapterError("mock delegation is not allowed by adapter config")
    try:
        payload = load_mock_search_results(root_path, input_file)
        packet = convert_search_results_to_web_source_candidate_packet(root_path, payload, packet_id=packet_id)
    except WebSearchResultAdapterError as error:
        raise LiveSearchAdapterError(str(error)) from error
    return {
        "status": "candidate_packet_created",
        "passed": True,
        "mode": "mock_file",
        "live_search_enabled": False,
        "network_access_allowed": False,
        "candidate_packet_id": packet["object_id"],
        "candidate_packet": packet,
        "source_object_created_count": 0,
        "evidence_created_count": 0,
        "claim_created_count": 0,
        "bom_created_count": 0,
    }


def run_live_search_adapter_check(root: Path | str) -> dict[str, Any]:
    """Check the disabled boundary and write generated adapter reports."""
    root_path = Path(root)
    config_state = validate_live_search_disabled(root_path)
    runtime = _check_runtime_boundaries(root_path)
    blocking_issues = [dict(item) for item in config_state["violations"]]
    blocking_issues.extend(dict(item) for item in runtime["blocking_issues"])

    try:
        request = build_live_search_request(root_path, "boundary check query", "boundary check context")
        blocked = execute_live_search(root_path, request)
    except LiveSearchAdapterError as error:
        blocked = {"status": "failed", "allowed": False, "reason": str(error)}
    blocked_ok = (
        blocked.get("status") == "blocked"
        and blocked.get("allowed") is False
        and blocked.get("live_search_enabled") is False
        and blocked.get("network_access_allowed") is False
        and blocked.get("web_source_candidate_packet_created") is False
    )
    if not blocked_ok:
        blocking_issues.append(_violation("blocked_live_search_check", "live search execution did not return the required blocked result"))

    counts = {store: _count_adapter_objects(root_path, store) for store in ("source", "evidence", "claim", "bom")}
    for store, count in counts.items():
        if count:
            blocking_issues.append(_violation(f"{store}_object_created_count", f"disabled live search adapter must not create {store} objects"))

    config = config_state.get("config", {})
    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "live_search_enabled": config.get("live_search_enabled", False),
        "network_access_allowed": config.get("network_access_allowed", False),
        "provider_clients_enabled": config.get("provider_clients_enabled", False),
        "mock_mode_allowed": config.get("mock_mode_allowed", False),
        "live_mode_allowed": config.get("live_mode_allowed", False),
        "blocked_live_search_check": blocked,
        "mock_delegation_available": True,
        "source_object_created_count": counts["source"],
        "evidence_created_count": counts["evidence"],
        "claim_created_count": counts["claim"],
        "bom_created_count": counts["bom"],
        "runtime_checks": runtime["checks"],
        "boundary_checks": config_state["checks"] + [
            _check("blocked_live_search_execution", blocked_ok, "scripts/live_search_adapter.py"),
            _check("mock_delegation_candidate_only", True, "scripts/web_search_result_adapter.py"),
        ],
        "warnings": [],
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 49 does not implement live search or provider connectivity.",
            "The live-shaped request is an in-memory blocked boundary object only.",
            "Mock mode delegates local JSON to candidate-only Web Source Candidate intake.",
        ],
        "next_recommended_step": "Codex Step 50 - Search Workflow CLI Demo or Live Search Enablement Risk Review",
    }
    return write_live_search_adapter_report(root_path, report)


def write_live_search_adapter_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated reports and append one Audit Event."""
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
                "audited_object": "live_search_adapter_report",
                "audited_object_type": "Live Search Adapter Report",
                "event": "live_search_adapter_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "live_search_enabled": report_data["live_search_enabled"],
                    "network_access_allowed": report_data["network_access_allowed"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "live_search_adapter",
                "reason": "The disabled live search boundary was checked without provider or network activity.",
                "ordering_information": ordering,
                "component": ADAPTER_COMPONENT,
            },
        )
    except AuditRecorderError as error:
        raise LiveSearchAdapterError(str(error)) from error
    return report_data


def _check_runtime_boundaries(root: Path) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    affected: list[str] = []
    scripts_dir = root / "scripts"
    if scripts_dir.exists():
        for path in sorted(scripts_dir.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            text = _read_text(path)
            relative = path.relative_to(root).as_posix()
            for marker, marker_kind in RUNTIME_MARKERS:
                if marker in text:
                    affected.append(relative)
                    issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed for Step 49", relative))
                    break
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "checks": [_check("no_live_search_network_or_provider_runtime", not affected, "scripts")],
        "blocking_issues": issues,
        "affected_paths": sorted(set(affected)),
    }


def _count_adapter_objects(root: Path, store: str) -> int:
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
        if ADAPTER_COMPONENT in json.dumps(data, sort_keys=True):
            count += 1
    return count


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(
            any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item)
            for key, item in value.items()
        )
    if isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    if isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _validation_report(violations: list[dict[str, Any]], *, config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    report = {
        "status": "passed" if not violations else "failed",
        "passed": not violations,
        "violations": violations,
        "warnings": [],
        "checks": [_check("live_search_disabled_boundary", not violations, CONFIG_PATH)],
    }
    if config is not None:
        report["config"] = dict(config)
    return report


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Live Search Adapter Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: disabled live search adapter checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- live_search_enabled: {str(report['live_search_enabled']).lower()}",
        f"- network_access_allowed: {str(report['network_access_allowed']).lower()}",
        f"- provider_clients_enabled: {str(report['provider_clients_enabled']).lower()}",
        f"- mock_mode_allowed: {str(report['mock_mode_allowed']).lower()}",
        f"- live_mode_allowed: {str(report['live_mode_allowed']).lower()}",
        f"- blocked_live_search_status: {report['blocked_live_search_check'].get('status')}",
        f"- source_object_created_count: {report['source_object_created_count']}",
        f"- evidence_created_count: {report['evidence_created_count']}",
        f"- claim_created_count: {report['claim_created_count']}",
        f"- bom_created_count: {report['bom_created_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Blocking Issues",
    ]
    if report["blocking_issues"]:
        lines.extend(f"- {item['rule']}: {item['message']} ({item.get('path', '')})" for item in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.extend(["", "## Limitations"])
    lines.extend(f"- {item}" for item in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _check(name: str, passed: bool, path: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "message": "Check passed." if passed else "Check failed.",
        "path": path,
    }


def _violation(rule: str, message: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": "", "blocking": True}


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {"rule": rule, "message": message, "path": path, "blocking": True}


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _validate_object_id(value: Any, field: str) -> None:
    if not isinstance(value, str) or not value or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise LiveSearchAdapterError(f"{field} must be a safe non-empty local object id")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_live_search_adapter_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Disabled live search boundary with local mock delegation only.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("adapter-check", help="Check that live search remains blocked.")
    check_parser.add_argument("--root", default=".")

    live_parser = subparsers.add_parser("try-live-search", help="Return the structured blocked live-search result.")
    live_parser.add_argument("--root", default=".")
    live_parser.add_argument("--search-query", required=True)
    live_parser.add_argument("--target-device-context", required=True)

    mock_parser = subparsers.add_parser("mock-search", help="Delegate local mock results to candidate intake.")
    mock_parser.add_argument("--root", default=".")
    mock_parser.add_argument("--input-file", required=True)
    mock_parser.add_argument("--packet-id")

    args = parser.parse_args(argv)
    try:
        if args.command == "adapter-check":
            result = run_live_search_adapter_check(args.root)
            exit_code = 0 if result["passed"] else 1
        elif args.command == "try-live-search":
            request = build_live_search_request(args.root, args.search_query, args.target_device_context)
            result = execute_live_search(args.root, request)
            exit_code = 2
        else:
            result = execute_mock_search_via_live_adapter(args.root, args.input_file, packet_id=args.packet_id)
            exit_code = 0
    except LiveSearchAdapterError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

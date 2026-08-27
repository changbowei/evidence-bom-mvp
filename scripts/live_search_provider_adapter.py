"""Disabled provider-neutral execution boundary for future search transport."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.live_search_provider_contract import (
    build_search_request,
    normalize_provider_response,
    validate_candidate_only_output,
    validate_search_request,
)
from scripts.live_search_runtime_config import get_live_search_runtime_config


REPORT_JSON = "live_search_provider_adapter_report.json"
REPORT_MD = "live_search_provider_adapter_report.md"


def get_provider_adapter_status(root: Path | str) -> dict[str, Any]:
    config = get_live_search_runtime_config(root)
    return {
        "status": "disabled", "passed": True,
        "live_search_enabled": config["live_search_enabled"],
        "network_access_allowed": config["network_access_allowed"],
        "provider_clients_enabled": config["provider_clients_enabled"],
        "provider_execution_allowed": False,
        "candidate_only_output_required": config["candidate_only_output_required"],
        "reason": "real provider execution is not implemented in this step",
    }


def build_provider_execution_plan(root: Path | str, request: Mapping[str, Any]) -> dict[str, Any]:
    validation = validate_search_request(request)
    if not validation["passed"]: raise ValueError("provider search request is invalid")
    status = get_provider_adapter_status(root)
    plan = {
        "object_type": "Provider Search Execution Plan", "request": dict(request),
        "provider_id": request.get("provider_id"), "provider_mode": request.get("provider_mode"),
        "explicit_operator_confirmation_required": True,
        "configuration_enablement_required": True,
        "live_search_enabled": status["live_search_enabled"],
        "network_access_allowed": status["network_access_allowed"],
        "provider_clients_enabled": status["provider_clients_enabled"],
        "provider_execution_allowed": False, "candidate_only_output_required": True,
        "source_creation_allowed": False, "evidence_creation_allowed": False,
        "claim_creation_allowed": False, "bom_creation_allowed": False,
    }
    validation = validate_provider_execution_plan(root, plan)
    if not validation["passed"]: raise ValueError("provider execution plan violates the disabled boundary")
    return plan


def validate_provider_execution_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    if plan.get("object_type") != "Provider Search Execution Plan": issues.append(_issue("object_type", "invalid provider execution plan"))
    if not validate_search_request(plan.get("request", {}))["passed"]: issues.append(_issue("request", "provider request is invalid"))
    for field in ("explicit_operator_confirmation_required", "configuration_enablement_required", "candidate_only_output_required"):
        if plan.get(field) is not True: issues.append(_issue(field, f"{field} must be true"))
    for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled", "provider_execution_allowed", "source_creation_allowed", "evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
        if plan.get(field) is not False: issues.append(_issue(field, f"{field} must remain false"))
    return _result(issues)


def execute_provider_search(root: Path | str, plan: Mapping[str, Any], confirm_live_search: bool = False) -> dict[str, Any]:
    """Always block real execution, including explicitly confirmed attempts."""
    validation = validate_provider_execution_plan(root, plan)
    return {
        "status": "blocked", "passed": validation["passed"], "allowed": False,
        "explicit_confirmation_received": confirm_live_search,
        "reason": "real provider execution not implemented in this step",
        "live_search_enabled": False, "network_access_allowed": False,
        "provider_clients_enabled": False, "provider_execution_allowed": False,
        "search_result_candidate_count": 0,
        "source_created_count": 0, "evidence_created_count": 0,
        "claim_created_count": 0, "bom_created_count": 0,
        "review_created_count": 0, "conflict_created_count": 0,
        "unknown_gap_created_count": 0, "network_access_performed": False,
        "blocking_issues": [] if validation["passed"] else validation["violations"],
    }


def normalize_provider_results(root: Path | str, request: Mapping[str, Any], raw_results: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return normalize_provider_response(request, raw_results)


def verify_candidate_only_boundary(root: Path | str, normalized_results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    request = {"search_run_id": "boundary", "search_query": "boundary", "target_device_context": "boundary", "provider_id": "boundary", "provider_mode": "boundary"}
    payload = {"object_type": "Search Result Candidate Payload", **request, "candidate_only_output_required": True, "source_creation_allowed": False, "evidence_creation_allowed": False, "claim_creation_allowed": False, "bom_creation_allowed": False, "results": [dict(item) for item in normalized_results]}
    return validate_candidate_only_output(payload)


def run_provider_adapter_contract_check(root: Path | str) -> dict[str, Any]:
    status = get_provider_adapter_status(root)
    request = build_search_request("web demo device housing material", "web demo device")
    plan = build_provider_execution_plan(root, request)
    blocked = execute_provider_search(root, plan, confirm_live_search=True)
    passed = status["passed"] and blocked["status"] == "blocked" and not blocked["allowed"] and all(blocked[field] == 0 for field in ("source_created_count", "evidence_created_count", "claim_created_count", "bom_created_count"))
    return {
        "status": "passed" if passed else "failed", "passed": passed,
        **{field: status[field] for field in ("live_search_enabled", "network_access_allowed", "provider_clients_enabled", "provider_execution_allowed", "candidate_only_output_required")},
        "confirmed_execution_result": blocked, "source_created_count": 0,
        "evidence_created_count": 0, "claim_created_count": 0, "bom_created_count": 0,
        "blocking_issues": [] if passed else [_issue("adapter_boundary", "disabled provider adapter boundary failed")],
        "limitations": ["Real provider transport is intentionally absent."],
    }


def write_provider_adapter_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    views = Path(root) / "views"; views.mkdir(parents=True, exist_ok=True); data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = ["# Live Search Provider Adapter Report", "", f"- status: `{data.get('status')}`", f"- provider_execution_allowed: `{str(data.get('provider_execution_allowed')).lower()}`", "", "Real provider execution remains blocked.", ""]
    (views / REPORT_MD).write_text("\n".join(lines), encoding="utf-8"); return data


def _issue(field: str, message: str) -> dict[str, str]: return {"field": field, "message": message}
def _result(issues: list[dict[str, str]]) -> dict[str, Any]: return {"status": "passed" if not issues else "failed", "passed": not issues, "violations": issues}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect the disabled provider adapter contract.")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("adapter-check"); check.add_argument("--root", default=".")
    plan_parser = sub.add_parser("plan-search"); plan_parser.add_argument("--root", default="."); plan_parser.add_argument("--search-query", required=True); plan_parser.add_argument("--target-device-context", required=True)
    args = parser.parse_args(argv)
    if args.command == "adapter-check": report = write_provider_adapter_report(args.root, run_provider_adapter_contract_check(args.root))
    else:
        request = build_search_request(args.search_query, args.target_device_context)
        plan = build_provider_execution_plan(args.root, request)
        report = plan
    print(json.dumps(report, indent=2, sort_keys=True)); return 0 if report.get("passed") else 1


if __name__ == "__main__": raise SystemExit(main())

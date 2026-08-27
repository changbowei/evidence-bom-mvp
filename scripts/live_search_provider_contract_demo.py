"""Offline provider normalization demo that stops at candidate payload."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Sequence

from scripts.fake_live_search_provider import execute_fake_provider
from scripts.live_search_provider_contract import build_search_request, build_search_result_candidate_payload, normalize_provider_response, validate_candidate_only_output
from scripts.live_search_url_policy import validate_search_result_url


def run_live_search_provider_contract_demo(root: Path | str) -> dict[str, Any]:
    raw = execute_fake_provider(root)
    request = build_search_request(raw["search_query"], raw["target_device_context"], search_run_id=raw["search_run_id"], provider_id=raw["provider_id"], provider_mode="offline_fake", maximum_results=20)
    normalized = normalize_provider_response(request, raw["results"])
    seen: dict[str, str] = {}; unsafe_count = 0; duplicate_count = 0
    for item in normalized:
        policy = validate_search_result_url(item["result_url"])
        item["url_policy_status"] = policy["status"]; item["normalized_url"] = policy["normalized_url"]
        item["url_policy_violations"] = policy["violations"]
        if not policy["passed"]: unsafe_count += 1
        canonical = policy["normalized_url"]
        item["duplicate_status"] = "unique"
        if canonical and canonical in seen: item["duplicate_status"] = "duplicate_candidate"; item["duplicate_of_result_id"] = seen[canonical]; duplicate_count += 1
        elif canonical: seen[canonical] = item["result_id"]
    payload = build_search_result_candidate_payload(request, normalized)
    boundary = validate_candidate_only_output(payload)
    passed = boundary["passed"] and unsafe_count >= 1 and duplicate_count >= 1 and raw["network_access_performed"] is False
    return {
        "status": "passed" if passed else "failed", "passed": passed,
        "provider_id": raw["provider_id"], "provider_contract_passed": boundary["passed"],
        "fake_provider_passed": raw["deterministic"] is True,
        "url_policy_passed": unsafe_count >= 1, "unsafe_result_count": unsafe_count,
        "duplicate_result_count": duplicate_count, "normalized_result_count": len(normalized),
        "candidate_payload": payload, "candidate_only_boundary_passed": boundary["passed"],
        "network_access_performed": False, "source_created_count": 0,
        "evidence_created_count": 0, "claim_created_count": 0, "bom_created_count": 0,
        "blocking_issues": [] if passed else [{"rule": "contract_demo", "message": "offline provider contract demo failed"}],
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the offline provider contract demo."); parser.add_argument("--root", default="."); args = parser.parse_args(argv)
    report = run_live_search_provider_contract_demo(args.root); print(json.dumps(report, indent=2, sort_keys=True)); return 0 if report["passed"] else 1


if __name__ == "__main__": raise SystemExit(main())

"""Provider-neutral request and candidate normalization contract."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from scripts.live_search_credentials import redact_secret


class LiveSearchProviderContractError(ValueError):
    """Raised when provider data violates the candidate-only contract."""


def build_search_request(
    search_query: str,
    target_device_context: str,
    *,
    search_run_id: str = "search_run_local_contract_001",
    requested_by: str = "operator",
    provider_id: str = "disabled",
    provider_mode: str = "contract_only",
    maximum_results: int = 10,
    timeout_seconds: int = 10,
    locale: str = "en",
    safe_search_mode: str = "strict",
    domain_allowlist: Sequence[str] | None = None,
    domain_denylist: Sequence[str] | None = None,
    network_access_requested: bool = False,
    live_search_requested: bool = False,
) -> dict[str, Any]:
    request = {
        "object_type": "Provider Search Request", "search_run_id": search_run_id,
        "search_query": search_query, "target_device_context": target_device_context,
        "requested_at": _now(), "requested_by": requested_by, "provider_id": provider_id,
        "provider_mode": provider_mode, "maximum_results": maximum_results,
        "timeout_seconds": timeout_seconds, "locale": locale,
        "safe_search_mode": safe_search_mode, "domain_allowlist": list(domain_allowlist or []),
        "domain_denylist": list(domain_denylist or []),
        "network_access_requested": network_access_requested,
        "live_search_requested": live_search_requested,
        "candidate_only_output_required": True, "audit_required": True,
    }
    validation = validate_search_request(request)
    if not validation["passed"]: raise LiveSearchProviderContractError(validation["violations"][0]["message"])
    return request


def validate_search_request(request: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, str]] = []
    if not isinstance(request, Mapping): return _result([_violation("request", "request must be an object")])
    for field in ("search_run_id", "search_query", "target_device_context", "requested_at", "requested_by", "provider_id", "provider_mode"):
        if not _text(request.get(field)): violations.append(_violation(field, f"{field} is required"))
    for field, lower, upper in (("maximum_results", 1, 50), ("timeout_seconds", 1, 30)):
        value = request.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or not lower <= value <= upper: violations.append(_violation(field, f"{field} is outside the safe contract range"))
    if request.get("candidate_only_output_required") is not True: violations.append(_violation("candidate_only_output_required", "candidate-only output is mandatory"))
    if request.get("audit_required") is not True: violations.append(_violation("audit_required", "search-run audit metadata is mandatory"))
    for field in ("network_access_requested", "live_search_requested"):
        if not isinstance(request.get(field), bool): violations.append(_violation(field, f"{field} must be boolean intent metadata"))
    return _result(violations)


def normalize_provider_result(request: Mapping[str, Any], raw_result: Mapping[str, Any], rank: int) -> dict[str, Any]:
    metadata = redact_sensitive_metadata(raw_result)
    result = {
        "result_id": str(raw_result.get("result_id") or raw_result.get("id") or f"{request['search_run_id']}_result_{rank:03d}"),
        "rank": rank, "result_title": str(raw_result.get("title", "")).strip(),
        "result_url": str(raw_result.get("url", "")).strip(),
        "result_snippet": str(raw_result.get("snippet", "")).strip(),
        "result_timestamp": str(raw_result.get("timestamp", "")),
        "provider_id": str(request["provider_id"]),
        "provider_result_id": str(raw_result.get("id", raw_result.get("result_id", ""))),
        "search_run_id": str(request["search_run_id"]), "search_query": str(request["search_query"]),
        "target_device_context": str(request["target_device_context"]),
        "retrieval_notes": str(raw_result.get("retrieval_notes", "provider response normalized as untrusted candidate data")),
        "provider_metadata_hash": calculate_provider_metadata_hash(metadata),
        "provenance_status": "captured", "evidence_status": "not_evidence",
        "source_status": "not_source", "candidate_status": "candidate",
        "qualification_required": True, "cache_required": True, "audit_required": True,
        "rank_is_not_authority": True, "snippet_is_not_evidence": True,
        "url_is_not_evidence": True,
    }
    validation = validate_normalized_search_result(result)
    if not validation["passed"]: raise LiveSearchProviderContractError(validation["violations"][0]["message"])
    return result


def normalize_provider_response(request: Mapping[str, Any], raw_results: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    validation = validate_search_request(request)
    if not validation["passed"]: raise LiveSearchProviderContractError("search request is invalid")
    if not isinstance(raw_results, Sequence) or isinstance(raw_results, (str, bytes)): raise LiveSearchProviderContractError("provider results must be a sequence")
    maximum = int(request["maximum_results"])
    return [normalize_provider_result(request, item, rank) for rank, item in enumerate(raw_results[:maximum], start=1) if isinstance(item, Mapping)]


def validate_normalized_search_result(result: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, str]] = []
    for field in ("result_id", "result_title", "result_url", "provider_id", "search_run_id", "search_query", "target_device_context", "provider_metadata_hash"):
        if not _text(result.get(field)): violations.append(_violation(field, f"{field} is required"))
    if not isinstance(result.get("rank"), int) or isinstance(result.get("rank"), bool) or result.get("rank", 0) < 1: violations.append(_violation("rank", "rank must be a positive integer"))
    expected = {"evidence_status": "not_evidence", "source_status": "not_source", "candidate_status": "candidate"}
    for field, value in expected.items():
        if result.get(field) != value: violations.append(_violation(field, f"{field} must be {value}"))
    for field in ("qualification_required", "cache_required", "audit_required", "rank_is_not_authority", "snippet_is_not_evidence", "url_is_not_evidence"):
        if result.get(field) is not True: violations.append(_violation(field, f"{field} must be true"))
    return _result(violations)


def build_search_result_candidate_payload(request: Mapping[str, Any], normalized_results: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    payload = {
        "object_type": "Search Result Candidate Payload", "search_run_id": request.get("search_run_id"),
        "search_query": request.get("search_query"), "target_device_context": request.get("target_device_context"),
        "provider_id": request.get("provider_id"), "provider_mode": request.get("provider_mode"),
        "live_search_requested": request.get("live_search_requested", False),
        "network_access_requested": request.get("network_access_requested", False),
        "candidate_only_output_required": True, "source_creation_allowed": False,
        "evidence_creation_allowed": False, "claim_creation_allowed": False,
        "bom_creation_allowed": False, "results": [dict(item) for item in normalized_results],
    }
    validation = validate_candidate_only_output(payload)
    if not validation["passed"]: raise LiveSearchProviderContractError(validation["violations"][0]["message"])
    return payload


def calculate_provider_metadata_hash(metadata: Any) -> str:
    serialized = json.dumps(redact_sensitive_metadata(metadata), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def redact_sensitive_metadata(metadata: Any) -> Any: return redact_secret(metadata)


def validate_candidate_only_output(payload: Mapping[str, Any]) -> dict[str, Any]:
    violations: list[dict[str, str]] = []
    if payload.get("object_type") != "Search Result Candidate Payload": violations.append(_violation("object_type", "output must remain a Search Result Candidate Payload"))
    if payload.get("candidate_only_output_required") is not True: violations.append(_violation("candidate_only_output_required", "candidate-only output is mandatory"))
    for field in ("source_creation_allowed", "evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
        if payload.get(field) is not False: violations.append(_violation(field, f"{field} must be false"))
    results = payload.get("results")
    if not isinstance(results, list): violations.append(_violation("results", "results must be a list"))
    else:
        for index, result in enumerate(results):
            validation = validate_normalized_search_result(result) if isinstance(result, Mapping) else _result([_violation("result", "result must be an object")])
            violations.extend(_violation(f"results[{index}].{item['field']}", item["message"]) for item in validation["violations"])
    serialized = json.dumps(payload, sort_keys=True)
    for marker in ("\"object_type\": \"Source\"", "\"object_type\": \"Evidence\"", "\"object_type\": \"Claim\"", "\"object_type\": \"BOM Item\""):
        if marker in serialized: violations.append(_violation("knowledge_boundary", "provider output must not contain knowledge-store objects"))
    return _result(violations)


def _now() -> str: return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def _text(value: Any) -> bool: return isinstance(value, str) and bool(value.strip())
def _violation(field: str, message: str) -> dict[str, str]: return {"field": field, "message": message}
def _result(violations: list[dict[str, str]]) -> dict[str, Any]: return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations}

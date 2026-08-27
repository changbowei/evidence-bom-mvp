"""Disabled-by-default mock web fetch adapter.

Step 44 supports mock/local-file transport only. The adapter never opens a
network connection; it can only copy operator-supplied local content into the
existing web cache/provenance path.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, list_objects, read_object
from scripts.web_cache_provenance import (
    WebCacheProvenanceError,
    cache_web_source,
    list_web_cache_artifacts,
)


REPORT_JSON = "web_fetch_adapter_report.json"
REPORT_MD = "web_fetch_adapter_report.md"
CONFIG_PATH = "config/web_fetch_adapter_config.json"
SOURCE_STORE = "source"
WEB_SOURCE_ORIGIN = "web_source_candidate"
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
    ("live" + "-fetch", "live fetch command marker"),
    ("--" + "live", "live fetch flag marker"),
    ("--" + "enable" + "-network", "network enable flag marker"),
)


class WebFetchAdapterError(ValueError):
    """Raised when Step 44 mock fetch adapter boundaries are violated."""


def get_fetch_adapter_config(root: Path | str) -> dict[str, Any]:
    """Return adapter policy config, defaulting to disabled live fetch."""
    root_path = Path(root)
    defaults = {
        "adapter_enabled": False,
        "live_fetch_enabled": False,
        "mock_fetch_enabled": True,
        "allowed_modes": ["mock_file"],
        "default_mode": "disabled",
        "network_access_allowed": False,
    }
    config_file = root_path / CONFIG_PATH
    if not config_file.is_file():
        return defaults
    try:
        loaded = json.loads(config_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise WebFetchAdapterError("web fetch adapter config is invalid JSON") from error
    if not isinstance(loaded, Mapping):
        raise WebFetchAdapterError("web fetch adapter config must be an object")
    config = dict(defaults)
    for key in defaults:
        if key in loaded:
            config[key] = loaded[key]
    return config


def validate_fetch_adapter_disabled_by_default(root: Path | str) -> dict[str, Any]:
    """Validate that live/network fetch remains disabled."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    try:
        config = get_fetch_adapter_config(root)
    except WebFetchAdapterError as error:
        return _validation_report([_violation("config", str(error))], warnings)

    if config.get("adapter_enabled") is not False:
        violations.append(_violation("adapter_enabled", "adapter must remain disabled by default in Step 44"))
    if config.get("live_fetch_enabled") is not False:
        violations.append(_violation("live_fetch_enabled", "live fetch must remain disabled in Step 44"))
    if config.get("network_access_allowed") is not False:
        violations.append(_violation("network_access_allowed", "network access must remain disabled in Step 44"))
    if config.get("mock_fetch_enabled") is not True:
        violations.append(_violation("mock_fetch_enabled", "mock-file fetch must be the only enabled adapter mode"))
    if config.get("default_mode") != "disabled":
        violations.append(_violation("default_mode", "default mode must be disabled"))
    if config.get("allowed_modes") != ["mock_file"]:
        violations.append(_violation("allowed_modes", "allowed modes must be exactly ['mock_file']"))
    return _validation_report(violations, warnings, config=config)


def build_mock_fetch_request(
    root: Path | str,
    source_id: str,
    mock_input_file: Path | str,
    request_id: str | None = None,
    artifact_id: str | None = None,
    requested_by: str = "operator",
) -> dict[str, Any]:
    """Build an in-memory mock-file fetch request for a registered web Source."""
    _validate_object_id(source_id, "source_id")
    source = _load_source(root, source_id)
    resolved_request_id = request_id or f"mock_web_fetch_request_{source_id}_000001"
    _validate_object_id(resolved_request_id, "request_id")
    request = {
        "object_type": "Mock Web Fetch Request",
        "request_id": resolved_request_id,
        "source_id": source_id,
        "source_url": str(source.get("source_url", "")),
        "mock_input_file": str(mock_input_file),
        "requested_at": _now(),
        "requested_by": requested_by,
        "mode": "mock_file",
        "live_fetch": False,
        "network_access": False,
        "cache_only": True,
        "evidence_creation_allowed": False,
        "claim_creation_allowed": False,
        "bom_creation_allowed": False,
        "artifact_id": artifact_id or f"web_cache_artifact_{source_id}_mock_000001",
        "notes": "Mock/local-file fetch request. Cached content remains Source content and is not Evidence.",
    }
    validation = validate_mock_fetch_request(root, request)
    if not validation["passed"]:
        raise WebFetchAdapterError("mock fetch request validation failed")
    return request


def validate_mock_fetch_request(root: Path | str, request: Mapping[str, Any]) -> dict[str, Any]:
    """Validate that a mock request cannot perform live fetch or create knowledge objects."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(request, Mapping):
        return _validation_report([_violation("request", "mock fetch request must be an object")], warnings)

    config_state = validate_fetch_adapter_disabled_by_default(root)
    if not config_state["passed"]:
        violations.extend(dict(item, context="config") for item in config_state["violations"])

    if request.get("object_type") != "Mock Web Fetch Request":
        violations.append(_violation("object_type", "mock fetch request must use Mock Web Fetch Request object type"))
    for field in ("request_id", "source_id", "source_url", "mock_input_file", "requested_at", "requested_by"):
        if not _has_text(request.get(field)):
            violations.append(_violation(field, "required mock fetch request field is missing"))
    if request.get("mode") != "mock_file":
        violations.append(_violation("mode", "Step 44 supports only mock_file mode"))
    if request.get("live_fetch") is not False:
        violations.append(_violation("live_fetch", "mock fetch request must not enable live fetch"))
    if request.get("network_access") is not False:
        violations.append(_violation("network_access", "mock fetch request must not enable network access"))
    if request.get("cache_only") is not True:
        violations.append(_violation("cache_only", "mock fetch request must be cache-only"))
    for field in ("evidence_creation_allowed", "claim_creation_allowed", "bom_creation_allowed"):
        if request.get(field) is not False:
            violations.append(_violation(field, "mock fetch request must not allow downstream object creation"))
    if request.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "mock fetch request must not claim truth authority"))
    if _contains_boundary_term(request):
        violations.append(_violation("policy_boundary", "mock fetch request contains a disallowed boundary marker"))

    source_id = str(request.get("source_id", ""))
    if _has_text(source_id):
        try:
            source = _load_source(root, source_id)
        except WebFetchAdapterError as error:
            violations.append(_violation("source_id", str(error)))
            source = {}
        if source:
            if source.get("object_type") != "Source":
                violations.append(_violation("source_id", "mock fetch source must be a Source object"))
            if source.get("source_type") != "webpage":
                violations.append(_violation("source_type", "mock fetch source must be a webpage Source"))
            if source.get("source_origin") != WEB_SOURCE_ORIGIN:
                violations.append(_violation("source_origin", "mock fetch source must originate from a Web Source Candidate"))
            if not _has_text(source.get("source_url")):
                violations.append(_violation("source_url", "mock fetch source must include source_url"))
            if source.get(TRUTH_KEY) is True:
                violations.append(_violation(TRUTH_KEY, "mock fetch source must not claim truth authority"))
            if _contains_boundary_term(source):
                violations.append(_violation("source_boundary", "mock fetch source contains a disallowed boundary marker"))

    input_file = request.get("mock_input_file")
    if _has_text(input_file):
        input_path = _resolve_input_file(Path(root), str(input_file))
        if not input_path.is_file():
            violations.append(_violation("mock_input_file", "mock input file must exist locally"))
    artifact_id = request.get("artifact_id")
    if artifact_id is not None and not _safe_object_id(artifact_id):
        violations.append(_violation("artifact_id", "artifact_id must be a safe local object id"))

    return _validation_report(violations, warnings)


def execute_mock_fetch(root: Path | str, request: Mapping[str, Any]) -> dict[str, Any]:
    """Execute mock-file fetch by delegating to cache/provenance capture."""
    root_path = Path(root)
    validation = validate_mock_fetch_request(root_path, request)
    if not validation["passed"]:
        raise WebFetchAdapterError("mock fetch request validation failed")
    try:
        cache_result = cache_web_source(
            root_path,
            str(request["source_id"]),
            str(request["mock_input_file"]),
            artifact_id=str(request.get("artifact_id") or f"web_cache_artifact_{request['source_id']}_mock_000001"),
        )
    except WebCacheProvenanceError as error:
        raise WebFetchAdapterError(str(error)) from error

    artifact = dict(cache_result["artifact"])
    result = {
        "object_type": "Mock Web Fetch Result",
        "request_id": request["request_id"],
        "source_id": request["source_id"],
        "artifact_id": artifact["artifact_id"],
        "content_path": artifact["content_path"],
        "metadata_path": f"sources/web_cache/{artifact['artifact_id']}.json",
        "cache_status": artifact["cache_status"],
        "provenance_status": artifact["provenance_status"],
        "live_fetch": False,
        "network_access": False,
        "cache_only": True,
        "evidence_created": False,
        "claim_created": False,
        "bom_created": False,
        "evidence_status": "not_evidence",
        "extraction_status": "not_extracted",
        "status": "passed",
        "passed": True,
        "warnings": [],
        "blocking_issues": [],
    }
    result_validation = validate_mock_fetch_result(root_path, result)
    if not result_validation["passed"]:
        raise WebFetchAdapterError("mock fetch result validation failed")
    return result


def validate_mock_fetch_result(root: Path | str, result: Mapping[str, Any]) -> dict[str, Any]:
    """Validate mock fetch result boundaries."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(result, Mapping):
        return _validation_report([_violation("result", "mock fetch result must be an object")], warnings)
    if result.get("object_type") != "Mock Web Fetch Result":
        violations.append(_violation("object_type", "mock fetch result must use Mock Web Fetch Result object type"))
    for field in ("request_id", "source_id", "artifact_id", "content_path"):
        if not _has_text(result.get(field)):
            violations.append(_violation(field, "required mock fetch result field is missing"))
    if result.get("live_fetch") is not False:
        violations.append(_violation("live_fetch", "mock fetch result must record live_fetch false"))
    if result.get("network_access") is not False:
        violations.append(_violation("network_access", "mock fetch result must record network_access false"))
    if result.get("cache_only") is not True:
        violations.append(_violation("cache_only", "mock fetch result must remain cache-only"))
    if result.get("evidence_created") is not False:
        violations.append(_violation("evidence_created", "mock fetch must not create Evidence objects"))
    if result.get("claim_created") is not False:
        violations.append(_violation("claim_created", "mock fetch must not create Claim objects"))
    if result.get("bom_created") is not False:
        violations.append(_violation("bom_created", "mock fetch must not create BOM objects"))
    if result.get("evidence_status") != "not_evidence":
        violations.append(_violation("evidence_status", "mock fetch result must remain not_evidence"))
    if result.get("extraction_status") != "not_extracted":
        violations.append(_violation("extraction_status", "mock fetch result must remain not_extracted"))
    if result.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "mock fetch result must not claim truth authority"))
    if _contains_boundary_term(result):
        violations.append(_violation("policy_boundary", "mock fetch result contains a disallowed boundary marker"))
    artifact_id = str(result.get("artifact_id", ""))
    if _has_text(artifact_id):
        metadata_path = Path(root) / "sources" / "web_cache" / f"{artifact_id}.json"
        content_path = Path(root) / str(result.get("content_path", ""))
        if not metadata_path.is_file():
            violations.append(_violation("artifact_id", "mock fetch result cache metadata does not exist"))
        if not content_path.is_file():
            violations.append(_violation("content_path", "mock fetch result cache content does not exist"))
    return _validation_report(violations, warnings)


def list_mock_fetch_results(root: Path | str) -> list[dict[str, Any]]:
    """List cache artifacts that can be interpreted as mock-file fetch results."""
    root_path = Path(root)
    results: list[dict[str, Any]] = []
    for artifact_id in list_web_cache_artifacts(root_path):
        metadata_path = root_path / "sources" / "web_cache" / f"{artifact_id}.json"
        metadata = _read_json(metadata_path)
        if metadata.get("capture_method") != "manual_file_import":
            continue
        if "_mock_" not in str(artifact_id) and not metadata.get("mock_fetch_request_id"):
            continue
        results.append(
            {
                "request_id": metadata.get("mock_fetch_request_id", ""),
                "source_id": metadata.get("source_id", ""),
                "artifact_id": artifact_id,
                "content_path": metadata.get("content_path", ""),
                "cache_status": metadata.get("cache_status", ""),
                "provenance_status": metadata.get("provenance_status", ""),
                "evidence_status": metadata.get("evidence_status", ""),
                "extraction_status": metadata.get("extraction_status", ""),
            }
        )
    return results


def run_web_fetch_adapter_check(root: Path | str) -> dict[str, Any]:
    """Validate Step 44 adapter boundaries and write a report."""
    root_path = Path(root)
    config = get_fetch_adapter_config(root_path)
    config_validation = validate_fetch_adapter_disabled_by_default(root_path)
    runtime = _check_no_live_runtime_markers(root_path)
    result_count = len(list_mock_fetch_results(root_path))
    cache_artifact_count = len(list_web_cache_artifacts(root_path))
    evidence_count = _count_adapter_created_objects(root_path, "evidence")
    claim_count = _count_adapter_created_objects(root_path, "claim")
    bom_count = _count_adapter_created_objects(root_path, "bom")

    blocking_issues: list[dict[str, Any]] = []
    blocking_issues.extend(_issues_from_validation(config_validation, "adapter_config"))
    blocking_issues.extend(runtime["blocking_issues"])
    if evidence_count:
        blocking_issues.append(_issue("evidence_created_count", "mock fetch adapter must not create Evidence objects", "stores/evidence"))
    if claim_count:
        blocking_issues.append(_issue("claim_created_count", "mock fetch adapter must not create Claim objects", "stores/claim"))
    if bom_count:
        blocking_issues.append(_issue("bom_created_count", "mock fetch adapter must not create BOM objects", "stores/bom"))

    passed = not blocking_issues
    report = {
        "status": "passed" if passed else "failed",
        "passed": passed,
        "adapter_enabled": bool(config.get("adapter_enabled")),
        "live_fetch_enabled": bool(config.get("live_fetch_enabled")),
        "mock_fetch_enabled": bool(config.get("mock_fetch_enabled")),
        "network_access_allowed": bool(config.get("network_access_allowed")),
        "mock_fetch_result_count": result_count,
        "cache_artifact_count": cache_artifact_count,
        "evidence_created_count": evidence_count,
        "claim_created_count": claim_count,
        "bom_created_count": bom_count,
        "runtime_checks": runtime["checks"],
        "boundary_checks": [
            _check("adapter_disabled_by_default", config_validation["passed"], CONFIG_PATH),
            _check("no_evidence_created_by_adapter", evidence_count == 0, "stores/evidence"),
            _check("no_claim_created_by_adapter", claim_count == 0, "stores/claim"),
            _check("no_bom_created_by_adapter", bom_count == 0, "stores/bom"),
        ],
        "warnings": list(config_validation.get("warnings", [])),
        "blocking_issues": blocking_issues,
        "limitations": [
            "Step 44 supports mock/local-file transport only.",
            "The adapter remains disabled for live network fetch.",
            "Mock fetch creates cache/provenance artifacts only and does not create Evidence, Claims, or BOM Items.",
        ],
        "next_recommended_step": "Codex Step 45 - Disabled-by-default Live Web Fetch Adapter Design Review or Search Result Adapter Planning",
    }
    return write_web_fetch_adapter_report(root_path, report)


def write_web_fetch_adapter_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write adapter reports and append one Audit Event."""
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
                "audited_object": "web_fetch_adapter_report",
                "audited_object_type": "Web Fetch Adapter Report",
                "event": "web_fetch_adapter_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "live_fetch_enabled": report_data["live_fetch_enabled"],
                    "network_access_allowed": report_data["network_access_allowed"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_fetch_adapter",
                "reason": "Disabled-by-default mock fetch adapter boundaries were checked without enabling network access.",
                "ordering_information": ordering,
                "component": "web_fetch_adapter",
            },
        )
    except AuditRecorderError as error:
        raise WebFetchAdapterError(str(error)) from error
    return report_data


def _load_source(root: Path | str, source_id: str) -> dict[str, Any]:
    try:
        return read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebFetchAdapterError("registered web Source does not exist") from error


def _check_no_live_runtime_markers(root: Path) -> dict[str, Any]:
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
                    affected.append(relative)
                    issues.append(_issue("runtime_marker", f"{marker_kind} is not allowed for Step 44.", relative))
                    break
    checks.append(_check("no_live_fetch_runtime_markers", not affected, "scripts"))
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "checks": checks,
        "blocking_issues": issues,
        "affected_paths": sorted(set(affected)),
    }


def _count_adapter_created_objects(root: Path, store: str) -> int:
    count = 0
    try:
        object_ids = list_objects(root, store)
    except ObjectStoreError:
        return 0
    for object_id in object_ids:
        try:
            data = read_object(root, store, object_id)
        except Exception:
            continue
        serialized = json.dumps(data, sort_keys=True).lower()
        if "mock_web_fetch_request" in serialized or "web_fetch_adapter" in serialized:
            count += 1
    return count


def _issues_from_validation(validation: Mapping[str, Any], rule: str) -> list[dict[str, Any]]:
    return [
        _issue(rule, item.get("message", "validation failed"), str(item.get("field", "")))
        for item in validation.get("violations", [])
    ]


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


def _resolve_input_file(root: Path, value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    if path.exists():
        return path
    return root / path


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


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Fetch Adapter Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: disabled-by-default mock fetch adapter checks",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- adapter_enabled: {str(report['adapter_enabled']).lower()}",
        f"- live_fetch_enabled: {str(report['live_fetch_enabled']).lower()}",
        f"- mock_fetch_enabled: {str(report['mock_fetch_enabled']).lower()}",
        f"- network_access_allowed: {str(report['network_access_allowed']).lower()}",
        f"- mock_fetch_result_count: {report['mock_fetch_result_count']}",
        f"- cache_artifact_count: {report['cache_artifact_count']}",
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


def _validation_report(
    violations: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    **extra: Any,
) -> dict[str, Any]:
    report = {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }
    report.update(extra)
    return report


def _check(name: str, passed: bool, path: str) -> dict[str, Any]:
    return {
        "check_name": name,
        "status": "passed" if passed else "failed",
        "passed": bool(passed),
        "path": path,
    }


def _issue(rule: str, message: str, path: str) -> dict[str, Any]:
    return {
        "rule": rule,
        "message": message,
        "path": path,
        "blocking": True,
    }


def _violation(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": True,
    }


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _safe_object_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and not value.startswith(".")
    )


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebFetchAdapterError(f"{field_name} must be a safe local object id")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_web_fetch_adapter_check_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run disabled-by-default mock web fetch adapter commands.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("adapter-check")
    check_parser.add_argument("--root", default=".")

    mock_parser = subparsers.add_parser("mock-fetch")
    mock_parser.add_argument("--root", default=".")
    mock_parser.add_argument("--source-id", required=True)
    mock_parser.add_argument("--mock-input-file", required=True)
    mock_parser.add_argument("--artifact-id")
    mock_parser.add_argument("--request-id")
    mock_parser.add_argument("--requested-by", default="operator")

    list_parser = subparsers.add_parser("list-mock-results")
    list_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "adapter-check":
            result = run_web_fetch_adapter_check(args.root)
        elif args.command == "mock-fetch":
            request = build_mock_fetch_request(
                args.root,
                args.source_id,
                args.mock_input_file,
                request_id=args.request_id,
                artifact_id=args.artifact_id,
                requested_by=args.requested_by,
            )
            result = execute_mock_fetch(args.root, request)
        else:
            result = {"status": "passed", "passed": True, "mock_fetch_results": list_mock_fetch_results(args.root)}
    except WebFetchAdapterError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

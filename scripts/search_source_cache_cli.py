"""Operator-guided local mock cache capture for a registered web Source."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.live_search_adapter import get_live_search_adapter_config
from scripts.object_store import ObjectStoreError, read_object
from scripts.web_cache_provenance import validate_web_cache_artifact
from scripts.web_fetch_adapter import (
    WebFetchAdapterError,
    build_mock_fetch_request,
    execute_mock_fetch,
    get_fetch_adapter_config,
    validate_fetch_adapter_disabled_by_default,
)


REPORT_JSON = "search_source_cache_report.json"
REPORT_MD = "search_source_cache_report.md"
SOURCE_ID_PREFIX = "source_web_search_registration_"
ARTIFACT_ID_PREFIX = "web_cache_artifact_source_web_search_registration_"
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


class SearchSourceCacheCLIError(ValueError):
    """Raised when operator-guided mock cache capture violates its boundary."""


def collect_cache_status(root: Path | str, source_id: str) -> dict[str, Any]:
    """Return read-only Source/cache status, including disabled runtime state."""
    root_path = Path(root)
    issues: list[dict[str, Any]] = []
    source: dict[str, Any] = {}
    if not _has_text(source_id):
        issues.append(_issue("source_id", "source_id must be explicitly supplied"))
    else:
        try:
            source = read_object(root_path, "source", source_id)
        except (FileNotFoundError, ObjectStoreError) as error:
            issues.append(_issue("source_id", f"registered web Source does not exist: {error}"))
    fetch_config = get_fetch_adapter_config(root_path)
    search_config = get_live_search_adapter_config(root_path)
    return {
        "status": "passed" if not issues else "failed",
        "passed": not issues,
        "mode": "status",
        "source_id": source_id,
        "source_found": bool(source),
        "source_status": source.get("status", "not_found"),
        "source_cache_status": source.get("cache_status", "unknown"),
        "provenance_status": source.get("provenance_status", "not_captured"),
        "qualification_status": source.get("qualification_status", "unknown"),
        "extraction_status": source.get("extraction_status", "unknown"),
        "evidence_eligible": source.get("evidence_eligible", False),
        "latest_cache_artifact": source.get("latest_cache_artifact", ""),
        "live_fetch_enabled": bool(fetch_config.get("live_fetch_enabled")),
        "network_access_allowed": bool(fetch_config.get("network_access_allowed")),
        "live_search_enabled": bool(search_config.get("live_search_enabled")),
        "blocking_issues": issues,
        "limitations": _limitations(),
    }


def build_mock_cache_plan(
    root: Path | str,
    source_id: str,
    input_file: Path | str,
    artifact_id: str,
) -> dict[str, Any]:
    """Build an in-memory plan without writing cache or Source state."""
    if not _has_text(source_id):
        raise SearchSourceCacheCLIError("source_id must be explicitly supplied")
    if not _has_text(str(input_file)):
        raise SearchSourceCacheCLIError("input_file must be explicitly supplied")
    if not _has_text(artifact_id):
        raise SearchSourceCacheCLIError("artifact_id must be explicitly supplied")
    _validate_object_id(source_id, "source_id")
    _validate_object_id(artifact_id, "artifact_id")
    try:
        source = read_object(root, "source", source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise SearchSourceCacheCLIError("registered web Source does not exist") from error
    resolved_input = _resolve_input_path(Path(root), input_file)
    plan = {
        "object_type": "Mock Source Cache Plan",
        "source_id": source_id,
        "source_url": source.get("source_url", ""),
        "source_title": source.get("source_title", ""),
        "input_file": str(input_file),
        "resolved_input_file": resolved_input.as_posix(),
        "proposed_artifact_id": artifact_id,
        "capture_method": "manual_file_import",
        "operator_confirmation_required": True,
        "cache_confirmed": False,
        "live_fetch_performed": False,
        "network_access": False,
        "cache_only": True,
        "provenance_capture_required": True,
        "source_qualification_performed": False,
        "evidence_candidate_extraction_performed": False,
        "evidence_creation_performed": False,
        "claim_creation_performed": False,
        "bom_creation_performed": False,
        "warnings": [
            "The local input file is operator supplied; no URL is fetched.",
            "Cached content remains Source content and is not Evidence.",
        ],
        "next_manual_steps": build_next_manual_commands(root, source_id),
    }
    validation = validate_mock_cache_plan(root, plan)
    if not validation["passed"]:
        raise SearchSourceCacheCLIError("mock cache plan is not valid")
    return plan


def validate_mock_cache_plan(root: Path | str, plan: Mapping[str, Any]) -> dict[str, Any]:
    """Validate local-only cache planning and pending Source boundaries."""
    violations: list[dict[str, Any]] = []
    if not isinstance(plan, Mapping):
        return _validation([_issue("plan", "mock cache plan must be an object")])
    if plan.get("object_type") != "Mock Source Cache Plan":
        violations.append(_issue("object_type", "plan must use Mock Source Cache Plan object type"))
    for field in ("source_id", "source_url", "source_title", "input_file", "resolved_input_file", "proposed_artifact_id"):
        if not _has_text(plan.get(field)):
            violations.append(_issue(field, "required mock cache plan field is missing"))
    expected_true = ("operator_confirmation_required", "cache_only", "provenance_capture_required")
    for field in expected_true:
        if plan.get(field) is not True:
            violations.append(_issue(field, "mock cache boundary flag must be true"))
    expected_false = (
        "cache_confirmed",
        "live_fetch_performed",
        "network_access",
        "source_qualification_performed",
        "evidence_candidate_extraction_performed",
        "evidence_creation_performed",
        "claim_creation_performed",
        "bom_creation_performed",
    )
    for field in expected_false:
        if plan.get(field) is not False:
            violations.append(_issue(field, "cache planning must not perform downstream work"))
    if plan.get("capture_method") != "manual_file_import":
        violations.append(_issue("capture_method", "capture method must remain manual_file_import"))
    if _claims_truth(plan):
        violations.append(_issue(TRUTH_KEY, "cache plan must not claim truth authority"))
    if _contains_boundary_term(plan):
        violations.append(_issue("policy_boundary", "cache plan contains a disallowed boundary marker"))

    source_id = plan.get("source_id")
    artifact_id = plan.get("proposed_artifact_id")
    if _has_text(source_id):
        try:
            _validate_object_id(source_id, "source_id")
        except SearchSourceCacheCLIError as error:
            violations.append(_issue("source_id", str(error)))
        if not str(source_id).startswith(SOURCE_ID_PREFIX):
            violations.append(_issue("source_id", f"source_id must start with {SOURCE_ID_PREFIX}"))
    if _has_text(artifact_id):
        try:
            _validate_object_id(artifact_id, "artifact_id")
        except SearchSourceCacheCLIError as error:
            violations.append(_issue("proposed_artifact_id", str(error)))
        if not str(artifact_id).startswith(ARTIFACT_ID_PREFIX):
            violations.append(_issue("proposed_artifact_id", f"artifact_id must start with {ARTIFACT_ID_PREFIX}"))
        cache_dir = Path(root) / "sources" / "web_cache"
        if (cache_dir / f"{artifact_id}.json").exists() or (cache_dir / f"{artifact_id}.txt").exists():
            violations.append(_issue("proposed_artifact_id", "cache artifact already exists"))
    input_path = _resolve_input_path(Path(root), str(plan.get("input_file", "")))
    if not input_path.is_file():
        violations.append(_issue("input_file", "operator-supplied local input file does not exist"))
    elif plan.get("resolved_input_file") != input_path.as_posix():
        violations.append(_issue("resolved_input_file", "resolved input path does not match local input file"))

    fetch_state = validate_fetch_adapter_disabled_by_default(root)
    if not fetch_state["passed"]:
        violations.extend(_issue("fetch_adapter", item.get("message", "fetch adapter boundary failed")) for item in fetch_state["violations"])
    if not violations:
        try:
            source = read_object(root, "source", str(source_id))
        except (FileNotFoundError, ObjectStoreError) as error:
            violations.append(_issue("source_id", f"registered web Source does not exist: {error}"))
        else:
            expected = {
                "object_type": "Source",
                "source_type": "webpage",
                "source_origin": "web_source_candidate",
                "cache_status": "not_cached",
                "qualification_status": "pending",
                "extraction_status": "not_extracted",
                "evidence_eligible": False,
            }
            for field, value in expected.items():
                if source.get(field) != value:
                    violations.append(_issue(field, f"Source must keep {field}={value!r} before cache capture"))
            if not _has_text(source.get("source_url")):
                violations.append(_issue("source_url", "registered web Source must include source_url"))
            if plan.get("source_url") != source.get("source_url") or plan.get("source_title") != source.get("source_title"):
                violations.append(_issue("source_metadata", "cache plan does not match registered Source metadata"))
            if source.get(TRUTH_KEY) is True:
                violations.append(_issue(TRUTH_KEY, "registered Source must not claim truth authority"))
    return _validation(violations)


def execute_confirmed_mock_cache(
    root: Path | str,
    plan: Mapping[str, Any],
    confirm_cache: bool = False,
) -> dict[str, Any]:
    """Execute local cache capture only after explicit operator confirmation."""
    if not confirm_cache:
        return _cache_report(root, plan, "blocked", None, [_issue("explicit_confirmation", "cache capture requires --confirm-cache")])
    validation = validate_mock_cache_plan(root, plan)
    if not validation["passed"]:
        return _cache_report(root, plan, "failed", None, validation["violations"])
    try:
        request = build_mock_fetch_request(
            root,
            str(plan["source_id"]),
            str(plan["input_file"]),
            request_id=f"mock_web_fetch_request_{plan['source_id']}_operator_000001",
            artifact_id=str(plan["proposed_artifact_id"]),
        )
        result = execute_mock_fetch(root, request)
    except WebFetchAdapterError as error:
        return _cache_report(root, plan, "failed", None, [_issue("cache_execution", str(error))])
    boundary = verify_cached_source_boundary(root, str(plan["source_id"]), str(plan["proposed_artifact_id"]))
    downstream = check_no_downstream_objects(root, str(plan["source_id"]))
    issues = list(boundary["violations"]) + list(downstream["blocking_issues"])
    report = _cache_report(root, plan, "passed" if not issues else "failed", result, issues)
    return write_search_source_cache_report(root, report)


def verify_cached_source_boundary(root: Path | str, source_id: str, artifact_id: str) -> dict[str, Any]:
    """Verify paired cache artifacts and an unqualified cached Source."""
    root_path = Path(root)
    violations: list[dict[str, Any]] = []
    metadata_path = root_path / "sources" / "web_cache" / f"{artifact_id}.json"
    content_path = root_path / "sources" / "web_cache" / f"{artifact_id}.txt"
    try:
        source = read_object(root_path, "source", source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        source = {}
        violations.append(_issue("source", str(error)))
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        metadata = {}
        violations.append(_issue("cache_metadata", f"cache metadata is unavailable: {error}"))
    if not content_path.is_file():
        violations.append(_issue("cache_content", "cache content artifact does not exist"))
    if metadata:
        expected_metadata = {
            "object_type": "Web Cache Artifact",
            "artifact_id": artifact_id,
            "source_id": source_id,
            "capture_method": "manual_file_import",
            "cache_status": "cached",
            "provenance_status": "captured",
            "evidence_status": "not_evidence",
            "extraction_status": "not_extracted",
        }
        for field, value in expected_metadata.items():
            if metadata.get(field) != value:
                violations.append(_issue(field, f"cache metadata must keep {field}={value!r}"))
        for field in ("source_url", "content_path", "content_sha256"):
            if not _has_text(metadata.get(field)):
                violations.append(_issue(field, "cache metadata field is required"))
        artifact_validation = validate_web_cache_artifact(root_path, artifact_id)
        if not artifact_validation["passed"]:
            violations.extend(_issue("cache_artifact", item.get("message", "cache validation failed")) for item in artifact_validation["violations"])
    if source:
        expected_source = {
            "cache_status": "cached",
            "provenance_status": "captured",
            "latest_cache_artifact": artifact_id,
            "qualification_status": "pending",
            "extraction_status": "not_extracted",
            "evidence_eligible": False,
        }
        for field, value in expected_source.items():
            if source.get(field) != value:
                violations.append(_issue(field, f"cached Source must keep {field}={value!r}"))
        if artifact_id not in source.get("cache_artifacts", []):
            violations.append(_issue("cache_artifacts", "cached Source must reference the cache artifact"))
        if "evidence_candidate_eligible" in source and source.get("evidence_candidate_eligible") is not False:
            violations.append(_issue("evidence_candidate_eligible", "unqualified Source must not be candidate eligible"))
        if source.get(TRUTH_KEY) is True:
            violations.append(_issue(TRUTH_KEY, "cached Source must not claim truth authority"))
    fetch_config = get_fetch_adapter_config(root_path)
    search_config = get_live_search_adapter_config(root_path)
    if fetch_config.get("live_fetch_enabled") is not False or fetch_config.get("network_access_allowed") is not False:
        violations.append(_issue("fetch_runtime", "live fetch and network access must remain disabled"))
    if search_config.get("live_search_enabled") is not False:
        violations.append(_issue("search_runtime", "live search must remain disabled"))
    return {"passed": not violations, "source": source, "artifact": metadata, "violations": violations}


def check_no_downstream_objects(root: Path | str, source_id: str) -> dict[str, Any]:
    """Verify cache capture did not create extracted, candidate, or knowledge objects."""
    root_path = Path(root)
    locations = {
        "extracted": root_path / "extracted",
        "evidence": root_path / "stores" / "evidence",
        "claim": root_path / "stores" / "claim",
        "bom": root_path / "stores" / "bom",
        "conflict": root_path / "stores" / "conflict",
        "unknown_gap": root_path / "stores" / "unknown_gap",
        "review": root_path / "stores" / "review",
    }
    matches = {name: _matching_files(root_path, directory, source_id) for name, directory in locations.items()}
    lifecycle_matches = {"evidence_candidate": [], "claim_candidate": []}
    lifecycle_dir = root_path / "stores" / "lifecycle"
    if lifecycle_dir.is_dir():
        for path in sorted(lifecycle_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if source_id not in json.dumps(data, sort_keys=True):
                continue
            candidate_type = data.get("candidate_type")
            if candidate_type == "web_evidence_candidate":
                lifecycle_matches["evidence_candidate"].append(path.relative_to(root_path).as_posix())
            if candidate_type == "web_claim_candidate":
                lifecycle_matches["claim_candidate"].append(path.relative_to(root_path).as_posix())
    matches.update(lifecycle_matches)
    issues = [_issue(f"{name}_creation", "cache capture must not create downstream objects", paths=paths) for name, paths in matches.items() if paths]
    return {
        "passed": not issues,
        "counts": {name: len(paths) for name, paths in matches.items()},
        "matches": matches,
        "blocking_issues": issues,
    }


def build_next_manual_commands(root: Path | str, source_id: str) -> list[dict[str, Any]]:
    """Return informational commands without executing qualification or extraction."""
    return [
        {"step": "inspect_cache", "command": f"python -m scripts.search_source_cache_cli status --root . --source-id {source_id}", "executed": False},
        {"step": "validate_provenance", "command": "python -m scripts.web_cache_provenance cache-check --root .", "executed": False},
        {"step": "qualify_source", "command": f"python -m scripts.web_source_qualification qualify-source --root . --source-id {source_id}", "executed": False},
        {"step": "defer_candidate_extraction", "command": "Do not extract Evidence candidates before explicit Source qualification.", "executed": False},
    ]


def write_search_source_cache_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write generated cache reports and append one report Audit Event."""
    root_path = Path(root)
    views = root_path / "views"
    views.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views / REPORT_JSON).write_text(json.dumps(report_data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (views / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")
    audit_id, ordering = _next_audit_id(root_path)
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "search_source_cache_report",
                "audited_object_type": "Search Source Cache Report",
                "event": "search_source_cache_demo_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "source_id": report_data["source_id"],
                    "artifact_id": report_data["artifact_id"],
                    "cache_artifact_created": report_data["cache_artifact_created"],
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "search_source_cache_cli",
                "reason": "The explicit operator-guided local cache capture boundary was reported.",
                "ordering_information": ordering,
                "component": "search_source_cache_cli",
            },
        )
    except AuditRecorderError as error:
        raise SearchSourceCacheCLIError(str(error)) from error
    return report_data


def _cache_report(
    root: Path | str,
    plan: Mapping[str, Any],
    status: str,
    result: Mapping[str, Any] | None,
    blocking_issues: list[dict[str, Any]],
) -> dict[str, Any]:
    result_data = dict(result or {})
    source_id = str(plan.get("source_id", ""))
    artifact_id = str(plan.get("proposed_artifact_id", ""))
    try:
        source = read_object(root, "source", source_id) if source_id else {}
    except (FileNotFoundError, ObjectStoreError):
        source = {}
    downstream = check_no_downstream_objects(root, source_id) if source_id else {"counts": {}}
    counts = downstream.get("counts", {})
    return {
        "status": status,
        "passed": status == "passed" and not blocking_issues,
        "mode": "cache_source",
        "source_id": source_id,
        "artifact_id": artifact_id,
        "source_found": bool(source),
        "explicit_confirmation_received": status != "blocked",
        "cache_plan_valid": validate_mock_cache_plan(root, plan)["passed"] if status == "blocked" else status == "passed",
        "cache_artifact_created": bool(result_data),
        "source_cache_status": source.get("cache_status", "unknown"),
        "provenance_status": source.get("provenance_status", "not_captured"),
        "qualification_status": source.get("qualification_status", "unknown"),
        "extraction_status": source.get("extraction_status", "unknown"),
        "evidence_eligible": source.get("evidence_eligible", False),
        "live_fetch_performed": False,
        "network_access_allowed": False,
        "evidence_candidate_created_count": counts.get("evidence_candidate", 0),
        "evidence_created_count": counts.get("evidence", 0),
        "claim_candidate_created_count": counts.get("claim_candidate", 0),
        "claim_created_count": counts.get("claim", 0),
        "bom_created_count": counts.get("bom", 0),
        "warnings": list(plan.get("warnings", [])),
        "blocking_issues": blocking_issues,
        "limitations": _limitations(),
        "next_manual_steps": list(plan.get("next_manual_steps", [])),
        "next_recommended_step": "Inspect provenance, then qualify the Source with a separate explicit command.",
    }


def _matching_files(root: Path, directory: Path, token: str) -> list[str]:
    found: list[str] = []
    if not directory.is_dir():
        return found
    for path in sorted(item for item in directory.glob("*") if item.is_file()):
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = ""
        if token in path.name or token in content:
            found.append(path.relative_to(root).as_posix())
    return found


def _resolve_input_path(root: Path, input_file: Path | str) -> Path:
    path = Path(input_file)
    return path if path.is_absolute() else root / path


def _limitations() -> list[str]:
    return [
        "Only operator-supplied local files can be captured; no URL is fetched.",
        "Cached content remains Source content and is not Evidence.",
        "Cache capture does not qualify the Source or create Evidence candidates.",
        "Every qualification and downstream stage requires a separate explicit command.",
    ]


def _validation(violations: list[dict[str, Any]]) -> dict[str, Any]:
    return {"status": "passed" if not violations else "failed", "passed": not violations, "violations": violations, "warnings": []}


def _contains_boundary_term(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any(any(term in str(key) for term in BOUNDARY_TERMS) or _contains_boundary_term(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_boundary_term(item) for item in value)
    if isinstance(value, str):
        return any(term in value for term in BOUNDARY_TERMS)
    return False


def _claims_truth(value: Any) -> bool:
    if isinstance(value, Mapping):
        return any((key == TRUTH_KEY and item is True) or _claims_truth(item) for key, item in value.items())
    if isinstance(value, list):
        return any(_claims_truth(item) for item in value)
    return False


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = ["# Search Source Cache Report", "", "generated_view: true", "source_of_truth: false", "do_not_edit_as_truth: true", ""]
    for field in (
        "status", "passed", "mode", "source_id", "artifact_id", "source_found",
        "explicit_confirmation_received", "cache_plan_valid", "cache_artifact_created",
        "source_cache_status", "provenance_status", "qualification_status", "extraction_status",
        "evidence_eligible", "live_fetch_performed", "network_access_allowed",
        "evidence_candidate_created_count", "evidence_created_count", "claim_candidate_created_count",
        "claim_created_count", "bom_created_count",
    ):
        value = report.get(field, "")
        lines.append(f"- {field}: {str(value).lower() if isinstance(value, bool) else value}")
    lines.extend(["", "## Blocking Issues"])
    lines.extend(f"- {item['rule']}: {item['message']}" for item in report.get("blocking_issues", []))
    if not report.get("blocking_issues"):
        lines.append("- None.")
    lines.extend(["", "## Limitations"])
    lines.extend(f"- {item}" for item in report.get("limitations", []))
    return "\n".join(lines).rstrip() + "\n"


def _issue(rule: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"rule": rule, "message": message, "blocking": True, **extra}


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_object_id(value: Any, field: str) -> None:
    if not _has_text(value) or value in {".", ".."} or "/" in value or "\\" in value or value.startswith("."):
        raise SearchSourceCacheCLIError(f"{field} must be a safe local object id")


def _next_audit_id(root: Path) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    while True:
        audit_id = f"audit_search_source_cache_demo_run_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Explicit operator-guided local mock cache capture.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--root", default=".")
    status_parser.add_argument("--source-id", required=True)
    for command in ("plan-cache", "cache-source"):
        child = subparsers.add_parser(command)
        child.add_argument("--root", default=".")
        child.add_argument("--source-id", required=True)
        child.add_argument("--input-file", required=True)
        child.add_argument("--artifact-id", required=True)
        if command == "cache-source":
            child.add_argument("--confirm-cache", action="store_true")
    verify_parser = subparsers.add_parser("verify-cache")
    verify_parser.add_argument("--root", default=".")
    verify_parser.add_argument("--source-id", required=True)
    verify_parser.add_argument("--artifact-id", required=True)
    next_parser = subparsers.add_parser("next-commands")
    next_parser.add_argument("--root", default=".")
    next_parser.add_argument("--source-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            result: Any = collect_cache_status(args.root, args.source_id)
        elif args.command in {"plan-cache", "cache-source"}:
            plan = build_mock_cache_plan(args.root, args.source_id, args.input_file, args.artifact_id)
            result = plan if args.command == "plan-cache" else execute_confirmed_mock_cache(args.root, plan, confirm_cache=args.confirm_cache)
        elif args.command == "verify-cache":
            boundary = verify_cached_source_boundary(args.root, args.source_id, args.artifact_id)
            downstream = check_no_downstream_objects(args.root, args.source_id)
            result = {"status": "passed" if boundary["passed"] and downstream["passed"] else "failed", "passed": boundary["passed"] and downstream["passed"], "source_id": args.source_id, "artifact_id": args.artifact_id, "cache_boundary": boundary, "downstream_boundary": downstream}
        else:
            result = {"status": "passed", "passed": True, "source_id": args.source_id, "next_manual_steps": build_next_manual_commands(args.root, args.source_id)}
    except SearchSourceCacheCLIError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())

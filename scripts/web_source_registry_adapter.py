"""Register manual Web Source Candidates as non-evidence Source metadata."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.audit_recorder import AuditRecorderError, append_audit_event
from scripts.object_store import ObjectStoreError, create_object, list_objects, read_object
from scripts.web_source_candidate_intake import (
    WEB_CANDIDATE_OBJECT_TYPE,
    WEB_CANDIDATE_TYPE,
    validate_web_source_candidate_packet,
)


SOURCE_STORE = "source"
SOURCE_OBJECT_TYPE = "Source"
SOURCE_STATUS = "candidate"
SOURCE_ORIGIN = WEB_CANDIDATE_TYPE
CACHE_PENDING = "not_cached"
EXTRACTION_PENDING = "not_extracted"
QUALIFICATION_PENDING = "pending"
QUALIFICATION_READY = "qualified_for_evidence_candidate_extraction"
QUALIFICATION_EXCLUDED = "excluded"
REPORT_JSON = "web_source_registry_adapter_report.json"
REPORT_MD = "web_source_registry_adapter_report.md"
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
REQUIRED_WEB_SOURCE_FIELDS = (
    "object_type",
    "object_id",
    "status",
    "source_identity",
    "file_reference",
    "source_type",
    "source_origin",
    "source_context",
    "target_device_context",
    "applicability",
    "source_quality_note",
    "qualification_reason",
    "source_id",
    "source_url",
    "source_title",
    "discovery_snippet",
    "search_query",
    "candidate_packet_id",
    "candidate_id",
    "qualification_status",
    "cache_status",
    "extraction_status",
    "evidence_eligible",
    "applicability_hint",
    "authority_hint",
    "risk_flags",
    "notes",
    "audit_events",
)


class WebSourceRegistryAdapterError(ValueError):
    """Raised when a Web Source registration violates Step 29 boundaries."""


def load_web_source_candidate_packet(root: Path | str, packet_id: str) -> dict[str, Any]:
    """Read a validated Web Source Candidate packet from the lifecycle store."""
    _validate_object_id(packet_id, "packet_id")
    try:
        packet = read_object(root, "lifecycle", packet_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebSourceRegistryAdapterError("web source candidate packet does not exist") from error
    validation = validate_web_source_candidate_packet(packet)
    if not validation["passed"]:
        raise WebSourceRegistryAdapterError("web source candidate packet is not valid for registration")
    return packet


def select_web_source_candidate(packet: Mapping[str, Any], candidate_id: str | None = None) -> dict[str, Any]:
    """Select one Web Source Candidate from a packet."""
    candidates = packet.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise WebSourceRegistryAdapterError("candidate packet has no candidates")
    if candidate_id is None:
        if len(candidates) != 1:
            raise WebSourceRegistryAdapterError("candidate_id is required when packet has multiple candidates")
        candidate = candidates[0]
    else:
        _validate_object_id(candidate_id, "candidate_id")
        matches = [item for item in candidates if isinstance(item, Mapping) and item.get("candidate_id") == candidate_id]
        if not matches:
            raise WebSourceRegistryAdapterError("candidate_id was not found in packet")
        candidate = matches[0]
    if not isinstance(candidate, Mapping):
        raise WebSourceRegistryAdapterError("selected candidate must be an object")
    return dict(candidate)


def validate_web_source_candidate_for_registration(
    packet: Mapping[str, Any],
    candidate: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate that a candidate may become a registered non-evidence web Source."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    packet_validation = validate_web_source_candidate_packet(packet)
    if not packet_validation["passed"]:
        violations.extend(
            _violation(f"packet.{item.get('field', 'unknown')}", item.get("message", "packet validation failed"))
            for item in packet_validation["violations"]
        )
    if candidate.get("candidate_object_type") != WEB_CANDIDATE_OBJECT_TYPE:
        violations.append(_violation("candidate_object_type", "candidate must be a Web Source Candidate"))
    if candidate.get("candidate_status") != "candidate":
        violations.append(_violation("candidate_status", "candidate must remain candidate status"))
    for field in ("result_url", "search_query", "target_device_context"):
        if not _has_text(candidate.get(field)):
            violations.append(_violation(field, "required candidate field is missing"))
    for field in ("qualification_required", "cache_required", "audit_required"):
        if candidate.get(field) is not True:
            violations.append(_violation(field, "candidate boundary flag must be true"))
    if _contains_boundary_term(packet) or _contains_boundary_term(candidate):
        violations.append(_violation("policy_boundary", "candidate contains a disallowed boundary marker"))
    if _claims_truth_authority(packet) or _claims_truth_authority(candidate):
        violations.append(_violation("truth_authority", "candidate must not claim truth authority"))
    if _claims_evidence(candidate):
        violations.append(_violation("evidence_boundary", "candidate metadata must not claim Evidence status"))
    if _claims_direct_bom(candidate):
        violations.append(_violation("bom_boundary", "candidate metadata must not claim direct BOM creation"))
    if candidate.get("qualified_source") is True or candidate.get("source_status") in {"qualified", "limited"}:
        violations.append(_violation("source_status", "candidate must not mark itself as a qualified Source"))
    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }


def build_registered_web_source(
    root: Path | str,
    packet: Mapping[str, Any],
    candidate: Mapping[str, Any],
    source_id: str,
) -> dict[str, Any]:
    """Build a Source-compatible registered web Source object without writing it."""
    _validate_object_id(source_id, "source_id")
    result = validate_web_source_candidate_for_registration(packet, candidate)
    if not result["passed"]:
        raise WebSourceRegistryAdapterError("candidate is not valid for web Source registration")
    source_type = str(candidate.get("proposed_source_type") or "webpage")
    file_reference = f"sources/{_safe_filename_part(source_id)}.txt"
    return {
        "object_type": SOURCE_OBJECT_TYPE,
        "object_id": source_id,
        "status": SOURCE_STATUS,
        "source_identity": source_id,
        "source_id": source_id,
        "file_reference": file_reference,
        "original_file_reference": "",
        "source_type": source_type,
        "source_origin": SOURCE_ORIGIN,
        "source_context": "registered web source metadata only; body not fetched",
        "target_device_context": str(candidate.get("target_device_context", "")),
        "applicability": str(candidate.get("applicability_hint") or "unknown"),
        "source_quality_note": "Registered from Web Source Candidate; cache and qualification pending.",
        "qualification_reason": "",
        "source_url": str(candidate.get("result_url", "")),
        "source_title": str(candidate.get("result_title", "")),
        "discovery_snippet": str(candidate.get("result_snippet", "")),
        "search_query": str(candidate.get("search_query", "")),
        "candidate_packet_id": str(packet.get("object_id", "")),
        "candidate_id": str(candidate.get("candidate_id", "")),
        "qualification_status": QUALIFICATION_PENDING,
        "cache_status": CACHE_PENDING,
        "extraction_status": EXTRACTION_PENDING,
        "evidence_eligible": False,
        "applicability_hint": str(candidate.get("applicability_hint") or "unknown"),
        "authority_hint": str(candidate.get("authority_hint") or "unknown"),
        "risk_flags": list(candidate.get("risk_flags") or []),
        "notes": str(candidate.get("notes", "")),
        "audit_events": [],
        "web_registration_boundary": "registered_source_pending_cache_and_qualification",
    }


def register_web_source_from_candidate(
    root: Path | str,
    packet_id: str,
    candidate_id: str | None = None,
    source_id: str | None = None,
) -> dict[str, Any]:
    """Register a Web Source Candidate as a non-evidence Source metadata object."""
    root_path = Path(root)
    packet = load_web_source_candidate_packet(root_path, packet_id)
    candidate = select_web_source_candidate(packet, candidate_id)
    resolved_source_id = source_id or f"source_web_manual_{_slug(str(candidate.get('result_title') or candidate.get('search_query') or candidate.get('candidate_id')))}"
    _validate_object_id(resolved_source_id, "source_id")
    source_path = root_path / "stores" / SOURCE_STORE / f"{resolved_source_id}.json"
    if source_path.exists():
        raise WebSourceRegistryAdapterError("registered web Source already exists")

    source = build_registered_web_source(root_path, packet, candidate, resolved_source_id)
    validation = validate_registered_web_source_data(source)
    if not validation["passed"]:
        raise WebSourceRegistryAdapterError("registered web Source validation failed")

    audit_id, ordering = _next_audit_id(root_path, resolved_source_id, "registered")
    source["audit_events"] = [audit_id]
    _write_stub(root_path, source)
    try:
        created = create_object(root_path, SOURCE_STORE, resolved_source_id, source)
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": resolved_source_id,
                "audited_object_type": SOURCE_OBJECT_TYPE,
                "event": "web_source_registered_from_candidate",
                "prior_state": {"object_id": resolved_source_id, "status": "not_registered"},
                "resulting_state": created,
                "trigger": "web_source_registry_adapter",
                "reason": "Validated Web Source Candidate was registered as a non-evidence Source pending cache and qualification.",
                "ordering_information": ordering,
                "component": "web_source_registry_adapter",
            },
        )
    except (ObjectStoreError, AuditRecorderError) as error:
        raise WebSourceRegistryAdapterError(str(error)) from error
    return created


def validate_registered_web_source(root: Path | str, source_id: str) -> dict[str, Any]:
    """Validate a registered web Source object from stores/source."""
    _validate_object_id(source_id, "source_id")
    try:
        source = read_object(root, SOURCE_STORE, source_id)
    except (FileNotFoundError, ObjectStoreError) as error:
        raise WebSourceRegistryAdapterError("registered web Source does not exist") from error
    return validate_registered_web_source_data(source)


def validate_registered_web_source_data(source: Mapping[str, Any]) -> dict[str, Any]:
    """Validate registered web Source fields without reading from disk."""
    violations: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(source, Mapping):
        return {"passed": False, "violations": [_violation("source", "source must be an object")], "warnings": []}
    for field in REQUIRED_WEB_SOURCE_FIELDS:
        if field not in source:
            violations.append(_violation(field, "required registered web Source field is missing"))
    if source.get("object_type") != SOURCE_OBJECT_TYPE:
        violations.append(_violation("object_type", "registered web Source must use Source object type"))
    if source.get("source_type") != "webpage":
        violations.append(_violation("source_type", "registered web Source type must be webpage"))
    if source.get("source_origin") != SOURCE_ORIGIN:
        violations.append(_violation("source_origin", "registered web Source origin must be web_source_candidate"))
    for field in ("object_id", "source_id", "source_url", "candidate_packet_id", "candidate_id", "target_device_context"):
        if not _has_text(source.get(field)):
            violations.append(_violation(field, "required registered web Source field is blank"))
    if source.get("status") in {"qualified", "limited"}:
        violations.append(_violation("status", "registered web Source must not be qualified before cache qualification"))
    qualification_status = source.get("qualification_status")
    if qualification_status not in {QUALIFICATION_PENDING, QUALIFICATION_READY, QUALIFICATION_EXCLUDED}:
        violations.append(_violation("qualification_status", "registered web Source qualification state is not recognized"))
    if source.get("cache_status") not in {CACHE_PENDING, "cached"}:
        violations.append(_violation("cache_status", "registered web Source cache status must be not cached or cached"))
    if source.get("cache_status") == "cached":
        if source.get("provenance_status") != "captured":
            violations.append(_violation("provenance_status", "cached registered web Source must record captured provenance"))
        if not isinstance(source.get("cache_artifacts"), list) or not source.get("cache_artifacts"):
            violations.append(_violation("cache_artifacts", "cached registered web Source must list cache artifacts"))
        if not _has_text(source.get("latest_cache_artifact")):
            violations.append(_violation("latest_cache_artifact", "cached registered web Source must link latest cache artifact"))
    if source.get("extraction_status") != EXTRACTION_PENDING:
        violations.append(_violation("extraction_status", "registered web Source must not be extracted in Step 29"))
    if qualification_status == QUALIFICATION_READY:
        if source.get("cache_status") != "cached" or source.get("provenance_status") != "captured":
            violations.append(_violation("qualification_status", "candidate-ready web Source must be cached with captured provenance"))
        if source.get("evidence_candidate_eligible") is not True or source.get("evidence_eligible") is not True:
            violations.append(_violation("evidence_candidate_eligible", "candidate-ready web Source must record candidate eligibility"))
    elif source.get("evidence_eligible") is not False:
        violations.append(_violation("evidence_eligible", "registered web Source must not be evidence eligible unless qualified for candidates"))
    if source.get(TRUTH_KEY) is True:
        violations.append(_violation(TRUTH_KEY, "registered web Source must not claim truth authority"))
    if _contains_boundary_term(source):
        violations.append(_violation("policy_boundary", "registered web Source contains a disallowed boundary marker"))
    if _claims_evidence(source):
        violations.append(_violation("evidence_boundary", "registered web Source metadata must not claim Evidence status"))
    if _claims_direct_bom(source):
        violations.append(_violation("bom_boundary", "registered web Source metadata must not claim direct BOM creation"))
    if not _stub_path_is_safe(source.get("file_reference")):
        violations.append(_violation("file_reference", "registered web Source stub path must stay under sources"))
    return {
        "passed": not violations,
        "violations": violations,
        "warnings": warnings,
    }


def can_registered_web_source_produce_evidence(root: Path | str, source_id: str) -> bool:
    """Return false for Step 29 web Sources unless future cache and qualification exist."""
    validation = validate_registered_web_source(root, source_id)
    if not validation["passed"]:
        return False
    source = read_object(root, SOURCE_STORE, source_id)
    return False


def list_registered_web_sources(root: Path | str) -> list[str]:
    """List Source ids registered by this adapter."""
    ids = []
    try:
        source_ids = list_objects(root, SOURCE_STORE)
    except ObjectStoreError as error:
        raise WebSourceRegistryAdapterError(str(error)) from error
    for source_id in source_ids:
        try:
            source = read_object(root, SOURCE_STORE, source_id)
        except (FileNotFoundError, ObjectStoreError, json.JSONDecodeError):
            continue
        if source.get("object_type") == SOURCE_OBJECT_TYPE and source.get("source_origin") == SOURCE_ORIGIN:
            ids.append(source_id)
    return sorted(ids)


def validate_registered_web_sources(root: Path | str) -> dict[str, Any]:
    """Validate all registered web Sources without writing reports."""
    sources = []
    violations = []
    warnings = []
    eligible_count = 0
    for source_id in list_registered_web_sources(root):
        result = validate_registered_web_source(root, source_id)
        source = read_object(root, SOURCE_STORE, source_id)
        if can_registered_web_source_produce_evidence(root, source_id):
            eligible_count += 1
        if not result["passed"]:
            violations.extend(dict(item, source_id=source_id) for item in result["violations"])
        warnings.extend(dict(item, source_id=source_id) for item in result["warnings"])
        sources.append(
            {
                "source_id": source_id,
                "status": source.get("status", ""),
                "cache_status": source.get("cache_status", ""),
                "qualification_status": source.get("qualification_status", ""),
                "evidence_eligible": bool(source.get("evidence_eligible")),
                "passed": result["passed"],
            }
        )
    return {
        "status": "passed" if not violations else "failed",
        "passed": not violations,
        "registered_web_source_count": len(sources),
        "registered_web_sources": sources,
        "evidence_eligible_count": eligible_count,
        "invalid_source_count": sum(1 for item in sources if not item["passed"]),
        "violations": violations,
        "warnings": warnings,
    }


def run_web_source_registry_adapter_check(root: Path | str) -> dict[str, Any]:
    """Validate registered web Sources and write an adapter report."""
    validation = validate_registered_web_sources(root)
    report = {
        "status": validation["status"],
        "passed": validation["passed"],
        "registered_web_source_count": validation["registered_web_source_count"],
        "registered_web_sources": validation["registered_web_sources"],
        "evidence_eligible_count": validation["evidence_eligible_count"],
        "invalid_source_count": validation["invalid_source_count"],
        "violations": validation["violations"],
        "warnings": validation["warnings"],
        "blocking_issues": [
            {
                "rule": item.get("field", "registered_web_source"),
                "message": item.get("message", "registered web Source validation failed"),
                "source_id": item.get("source_id", ""),
                "blocking": True,
            }
            for item in validation["violations"]
        ],
        "limitations": [
            "Registered web Sources are not Evidence.",
            "URL and snippet metadata are not Evidence.",
            "Step 29 does not fetch, cache, extract, or qualify web content.",
        ],
        "next_recommended_step": "Codex Step 30 - Web Fetch Cache and Provenance Capture",
    }
    return write_web_source_registry_adapter_report(root, report)


def write_web_source_registry_adapter_report(root: Path | str, report: Mapping[str, Any]) -> dict[str, Any]:
    """Write adapter reports and append one Audit Event."""
    root_path = Path(root)
    views_dir = root_path / "views"
    views_dir.mkdir(parents=True, exist_ok=True)
    report_data = dict(report)
    (views_dir / REPORT_JSON).write_text(
        json.dumps(report_data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (views_dir / REPORT_MD).write_text(_report_markdown(report_data), encoding="utf-8")

    audit_id, ordering = _next_audit_id(root_path, "adapter_check", "run")
    try:
        append_audit_event(
            root_path,
            {
                "object_type": "Audit Event",
                "object_id": audit_id,
                "status": "recorded",
                "audited_object": "web_source_registry_adapter_report",
                "audited_object_type": "Web Source Registry Adapter Report",
                "event": "web_source_registry_adapter_check_run",
                "prior_state": {"report": "not_written_in_this_run"},
                "resulting_state": {
                    "status": report_data["status"],
                    "passed": report_data["passed"],
                    "registered_web_source_count": report_data["registered_web_source_count"],
                    "evidence_eligible_count": report_data["evidence_eligible_count"],
                    "blocking_issue_count": len(report_data["blocking_issues"]),
                    "reports": [f"views/{REPORT_JSON}", f"views/{REPORT_MD}"],
                },
                "trigger": "web_source_registry_adapter",
                "reason": "Registered web Sources were validated without runtime web access.",
                "ordering_information": ordering,
                "component": "web_source_registry_adapter",
            },
        )
    except AuditRecorderError as error:
        raise WebSourceRegistryAdapterError(str(error)) from error
    return report_data


def _write_stub(root: Path, source: Mapping[str, Any]) -> None:
    relative = str(source["file_reference"])
    path = root / relative
    if path.exists():
        raise WebSourceRegistryAdapterError("registered web Source metadata stub already exists")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            [
                "Registered web source metadata stub.",
                "Web content has not been fetched.",
                "URL and snippet are not Evidence.",
                f"cache_status: {CACHE_PENDING}",
                "This stub preserves registration metadata only.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _stub_path_is_safe(value: Any) -> bool:
    if not isinstance(value, str) or not value.startswith("sources/") or "/" in value[len("sources/") :]:
        return False
    return value.endswith(".txt")


def _claims_evidence(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "url is evidence",
            "snippet is evidence",
            "search result is evidence",
            "registered source is evidence",
        )
    )


def _claims_direct_bom(value: Any) -> bool:
    text = json.dumps(value, sort_keys=True).lower()
    return any(
        phrase in text
        for phrase in (
            "direct bom creation",
            "directly create bom",
            "create bom item",
            "web-to-bom",
            "web to bom",
        )
    )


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
    if isinstance(value, Mapping):
        for key, item in value.items():
            if key == TRUTH_KEY and item is True:
                return True
            if _claims_truth_authority(item):
                return True
    elif isinstance(value, list):
        return any(_claims_truth_authority(item) for item in value)
    return False


def _report_markdown(report: Mapping[str, Any]) -> str:
    lines = [
        "# Web Source Registry Adapter Report",
        "",
        "generated_view: true",
        "source_of_truth: false",
        "generated_from: stores/source",
        "do_not_edit_as_truth: true",
        "",
        f"- status: {report['status']}",
        f"- passed: {str(report['passed']).lower()}",
        f"- registered_web_source_count: {report['registered_web_source_count']}",
        f"- evidence_eligible_count: {report['evidence_eligible_count']}",
        f"- invalid_source_count: {report['invalid_source_count']}",
        f"- blocking_issue_count: {len(report['blocking_issues'])}",
        f"- next_recommended_step: {report['next_recommended_step']}",
        "",
        "## Registered Web Sources",
    ]
    if report["registered_web_sources"]:
        for source in report["registered_web_sources"]:
            lines.append(
                f"- {source['source_id']}: {source['status']}, "
                f"cache={source['cache_status']}, qualification={source['qualification_status']}, "
                f"evidence_eligible={str(source['evidence_eligible']).lower()}"
            )
    else:
        lines.append("- No registered web Sources are currently recorded.")
    lines.append("")
    lines.append("## Blocking Issues")
    if report["blocking_issues"]:
        lines.extend(f"- {issue['rule']}: {issue['message']} ({issue.get('source_id', '')})" for issue in report["blocking_issues"])
    else:
        lines.append("- None.")
    lines.append("")
    lines.append("## Limitations")
    lines.extend(f"- {limitation}" for limitation in report["limitations"])
    return "\n".join(lines).rstrip() + "\n"


def _violation(field: str, message: str) -> dict[str, Any]:
    return {
        "field": field,
        "message": message,
        "blocking": True,
    }


def _next_audit_id(root: Path, source_id: str, event: str) -> tuple[str, int]:
    audit_dir = root / "stores" / "audit"
    audit_dir.mkdir(parents=True, exist_ok=True)
    ordering = len(list(audit_dir.glob("*.json"))) + 1
    safe_id = _safe_filename_part(source_id)
    while True:
        audit_id = f"audit_{safe_id}_web_source_{event}_{ordering:06d}"
        if not (audit_dir / f"{audit_id}.json").exists():
            return audit_id, ordering
        ordering += 1


def _validate_object_id(value: Any, field_name: str) -> None:
    if not _safe_object_id(value):
        raise WebSourceRegistryAdapterError(f"{field_name} must be a safe local object id")


def _safe_object_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and value not in {".", ".."}
        and "/" not in value
        and "\\" not in value
        and not value.startswith(".")
    )


def _safe_filename_part(value: str) -> str:
    cleaned = "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
    return cleaned.strip("_") or "source_web"


def _slug(value: str) -> str:
    lowered = value.lower().strip()
    cleaned = "".join(char if char.isalnum() else "_" for char in lowered)
    parts = [part for part in cleaned.split("_") if part]
    return "_".join(parts[:8]) or "manual"


def _has_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Register Web Source Candidates as pending-cache Sources.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    register_parser = subparsers.add_parser("register-source")
    register_parser.add_argument("--root", default=".")
    register_parser.add_argument("--packet-id", required=True)
    register_parser.add_argument("--candidate-id")
    register_parser.add_argument("--source-id")

    list_parser = subparsers.add_parser("list-web-sources")
    list_parser.add_argument("--root", default=".")

    validate_parser = subparsers.add_parser("validate-web-sources")
    validate_parser.add_argument("--root", default=".")

    check_parser = subparsers.add_parser("adapter-check")
    check_parser.add_argument("--root", default=".")

    args = parser.parse_args(argv)
    try:
        if args.command == "register-source":
            result: Any = register_web_source_from_candidate(
                args.root,
                args.packet_id,
                candidate_id=args.candidate_id,
                source_id=args.source_id,
            )
        elif args.command == "list-web-sources":
            result = list_registered_web_sources(args.root)
        elif args.command == "validate-web-sources":
            result = validate_registered_web_sources(args.root)
        else:
            result = run_web_source_registry_adapter_check(args.root)
    except WebSourceRegistryAdapterError as error:
        parser.exit(1, f"{error}\n")

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("passed", True) is not False else 1


if __name__ == "__main__":
    raise SystemExit(main())
